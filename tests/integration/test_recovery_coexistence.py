"""Exercise installed Alexa recovery alongside the upstream 2.10.14 restart guards."""

import ast
import asyncio
import inspect
import json
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from unittest.mock import AsyncMock, Mock

from music_assistant_models.enums import PlaybackState
from music_assistant.controllers.player_queues.controller import PlayerQueuesController


QUEUE = "Office speakers"
STREAM = "/flow/session/Office%20speakers/start/Office.mp3"


class Controller:
    """Use installed recovery methods with offline player dispatch and one playback lock."""

    recover_alexa_flow = PlayerQueuesController.recover_alexa_flow
    _restart_lost_flow_stream = PlayerQueuesController._restart_lost_flow_stream
    _lost_flow_stream_restartable = PlayerQueuesController._lost_flow_stream_restartable
    _get_flow_queue_stream_index = PlayerQueuesController._get_flow_queue_stream_index
    _verify_alexa_flow_restart = PlayerQueuesController._verify_alexa_flow_restart


def fixture():
    controller = Controller()
    queue = N(
        queue_id=QUEUE, state=PlaybackState.PLAYING, ended=False, active=True,
        available=True, flow_mode=True, current_index=0, elapsed_time=9999,
        extra_attributes={},
    )
    items = [
        N(queue_item_id="one", duration=120,
          streamdetails=N(seconds_streamed=100, seek_position=20), extra_attributes={}),
        N(queue_item_id="two", duration=200,
          streamdetails=N(seconds_streamed=None, seek_position=0), extra_attributes={}),
    ]
    data = N(
        queue=queue, session_id="session", flow_buffer_completed=None,
        play_action_refcount=0,
        flow_mode_stream_log=[
            N(queue_item_id="one", seconds_streamed=100),
            N(queue_item_id="two", seconds_streamed=None),
        ],
    )
    player = N(
        provider=N(domain="alexa"), state=N(active_group=None, synced_to=None),
        _last_stream_url="http://internal:8097" + STREAM,
    )
    lock = asyncio.Lock()
    controller._queue_data = {QUEUE: data}
    controller.queue_data_or_none = controller._queue_data.get
    controller.mass = N(players=N(
        get_player=lambda _: player, get_group_and_player_lock=lambda _: lock,
    ))
    # The preserved .9 overlay schedules a separate 45-second verification.
    # Record it without running real timers/I/O in this offline dispatch test.
    controller.verification_tasks = []
    def create_task(coroutine, *, task_id):
        controller.verification_tasks.append(task_id)
        coroutine.close()
    controller.mass.create_task = create_task
    controller._check_player_permission = Mock()
    controller.signal_update = Mock()
    controller.on_player_update = Mock()
    controller.index_by_id = lambda _, item_id: next(
        (index for index, item in enumerate(items) if item.queue_item_id == item_id), None)
    controller.get_item = lambda _, index: (
        items[index] if isinstance(index, int) and index < len(items)
        else next((item for item in items if item.queue_item_id == index), None))

    def start_new_session(*_args, **_kwargs):
        assert lock.locked(), "Recovery must dispatch under the playback lock"
        data.session_id = "new-session"
        player._last_stream_url = player._last_stream_url.replace("session/", "new-session/")

    controller._play_index = AsyncMock(side_effect=start_new_session)
    controller.resume = AsyncMock(side_effect=start_new_session)
    return controller, data, player


class InstalledCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_upstream_restart_wins_and_old_alexa_event_is_rejected(self):
        controller, _, _ = fixture()
        await controller._restart_lost_flow_stream(QUEUE, "session")
        result = await controller.recover_alexa_flow(QUEUE, STREAM, 150000)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "stale_or_inactive")
        controller.resume.assert_awaited_once_with(QUEUE, fade_in=False)
        controller._play_index.assert_not_awaited()
        self.assertEqual(controller.verification_tasks,
                         [f"verify_alexa_flow_restart_{QUEUE}_new-session"])

    async def test_alexa_recovery_wins_and_pending_upstream_restart_is_rejected(self):
        controller, _, _ = fixture()
        result = await controller.recover_alexa_flow(QUEUE, STREAM, 150000)
        self.assertTrue(result["ok"])
        await controller._restart_lost_flow_stream(QUEUE, "session")
        controller._play_index.assert_awaited_once_with(QUEUE, "two", 48, False)
        controller.resume.assert_not_awaited()

    async def test_stopped_session_blocks_both_recovery_paths(self):
        controller, data, _ = fixture()
        data.session_id = None
        await controller._restart_lost_flow_stream(QUEUE, "session")
        self.assertFalse((await controller.recover_alexa_flow(QUEUE, STREAM, 150000))["ok"])
        controller._play_index.assert_not_awaited()
        controller.resume.assert_not_awaited()

    async def test_paused_queue_blocks_both_recovery_paths(self):
        controller, data, _ = fixture()
        data.queue.state = PlaybackState.PAUSED
        await controller._restart_lost_flow_stream(QUEUE, "session")
        self.assertFalse((await controller.recover_alexa_flow(QUEUE, STREAM, 150000))["ok"])
        controller._play_index.assert_not_awaited()
        controller.resume.assert_not_awaited()

    def test_pinned_flow_mapper_matches_installed_upstream_method(self):
        root = Path(__file__).resolve().parents[2]
        pinned_source = (root / "tests/alexa_offset/pinned_flow_mapper.py").read_text()
        # Preserve the exact .9 audiobook producer-offset fixes as well as the
        # .7 reliable-paused-position guard below; .10 changes neither.
        changes = json.loads((root / "music_assistant_alarm_clock/alexa_lost_flow_state.json").read_text())
        mapper_edits = changes["controllers/player_queues/playback_tracker.py"][1:]
        self.assertEqual(len(mapper_edits), 2)
        for old, new in mapper_edits:
            self.assertEqual(pinned_source.count(old), 1)
            pinned_source = pinned_source.replace(old, new, 1)
        pinned = ast.parse(pinned_source)
        expected = next(node for node in ast.walk(pinned)
                        if isinstance(node, ast.FunctionDef)
                        and node.name == "_get_flow_queue_stream_index")
        actual = ast.parse("class Host:\n" + inspect.getsource(
            PlayerQueuesController._get_flow_queue_stream_index)).body[0].body[0]
        guard = ast.parse('if not (player.state.playback_state == PlaybackState.PLAYING or ('
                          'player.state.playback_state == PlaybackState.PAUSED and '
                          'getattr(player, "echo_paused_position_reliable", False))): pass').body[0].test
        self.assertEqual(ast.dump(actual.body[-2].test), ast.dump(guard))
        actual.body[-2].test = expected.body[-2].test
        self.assertEqual(ast.dump(actual, include_attributes=False),
                         ast.dump(expected, include_attributes=False))


if __name__ == "__main__":
    unittest.main()

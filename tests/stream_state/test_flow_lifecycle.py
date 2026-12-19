"""Exercise actual Alexa polling, session retirement and queue publication with fake I/O."""

from copy import deepcopy
from contextlib import nullcontext
import importlib.util
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock, patch

from music_assistant.constants import ATTR_ANNOUNCEMENT_IN_PROGRESS
from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant.controllers.player_queues.helpers import CompareState
from music_assistant.controllers.player_queues.state import PlayerQueueData
from music_assistant.providers.alexa import AlexaPlayer
from music_assistant.providers.alexa.echo_state import EchoPlaybackState, stream_key
from music_assistant_models.enums import MediaType, PlaybackState, PlayerType
from music_assistant_models.player import PlayerMedia
from music_assistant_models.player_queue import PlayerQueue, PlayLogEntry
from music_assistant_models.queue_item import QueueItem


class EchoFixture(AlexaPlayer):
    """Expose a single attached output as the speaker in this offline harness."""

    flow_mode = True
    player_id = "speaker"
    name = "Speaker"
    state = property(lambda self: self._state)
    extra_data = property(lambda self: self._extra_data)
    type = property(lambda self: self.state.type)
    synced_to = active_group = None

    def resolve_output_protocol(self):
        return self


class Harness:
    def __init__(self, *, delivered=True, seconds=120, elapsed=200):
        self.now = 0.0
        self.player = p = EchoFixture.__new__(EchoFixture)
        p._player = p
        p._protocol_id = "speaker"
        p._playback_generation = 0
        p._missing_flow = None
        p._read_volume = AsyncMock()
        p.attached_protocols = {"speaker": p}
        p._provider = NS()
        p._volume_read_at = 0
        p.logger = Mock()
        p._extra_data = {}
        p._echo_reports = EchoPlaybackState()
        p._last_stream_url = "https://example.test/flow/session/speaker/item/speaker.mp3"
        p._last_meta_checksum = "old-metadata"
        p._attr_current_media = PlayerMedia(
            uri="library://track/1", source_id="speaker", title="Parked item"
        )
        p._attr_playback_state = PlaybackState.PLAYING
        p._attr_elapsed_time = elapsed
        p._attr_elapsed_time_last_updated = time.time()
        p._state = NS(
            type=PlayerType.PLAYER, name="Speaker", available=True,
            playback_state=PlaybackState.PLAYING, active_source="speaker",
            active_group=None, synced_to=None, group_members=[],
        )
        self.item = QueueItem("speaker", "item", "Parked item", 223)
        self.queue = q = PlayerQueue(
            queue_id="speaker", active=True, display_name="Speaker", available=True,
            items=1, state=PlaybackState.PLAYING, current_index=0,
            current_item=self.item, elapsed_time=48, resume_pos=48,
            flow_mode=True,
        )
        self.data = d = PlayerQueueData(
            queue=q, items=[self.item], userid="owner-a", playback_profile_known=True,
            session_id="session", flow_audio_written_session="session" if delivered else None,
            flow_mode_stream_log=[PlayLogEntry("item", seconds_streamed=seconds)],
            flow_buffer_completed="session", flow_queue_exhausted="session",
        )
        d.prev_state = CompareState(
            queue_id="speaker", state=PlaybackState.PLAYING,
            current_item_id="item", next_item_id=None, current_item=self.item,
            elapsed_time=48, last_playing_elapsed_time=48, stream_title=None,
            codec_type=None, output_player_ids=["speaker"],
        )
        self.queues = c = PlayerQueuesController.__new__(PlayerQueuesController)
        c._queue_data = {"speaker": d}
        c._chapters = NS(observe=Mock())
        c.logger = Mock()
        c.get = lambda _queue_id: q
        c._update_current_index_from_player = Mock(return_value=True)
        c._get_output_player_ids = Mock(return_value={"speaker"})
        c._handle_playback_progress_report = Mock()
        c._handle_end_of_queue = Mock()
        c._cleanup_queue_audio_data = AsyncMock()
        c.is_smart_shuffle_active = Mock(return_value=False)
        c.signal_update = Mock()
        self.tasks = []

        def schedule(coroutine, **kwargs):
            self.tasks.append(kwargs)
            coroutine.close()

        c.mass = p.mass = NS(
            player_queues=c,
            providers=[], cancel_task=Mock(), players=NS(get_player=Mock(return_value=p), get_playback_protocol=Mock(return_value=p)),
            streams=NS(
                audio=Mock(), _queue_stream_requests=NS(_open_streams={}), audio_processing=NS(clear=Mock()),
                is_smart_fades_active=Mock(return_value=False),
            ),
            create_task=schedule, get_task=Mock(return_value=None), loop=NS(time=time.monotonic),
        )
        p.update_state = Mock(side_effect=self.publish)

    def publish(self):
        self.player._state.playback_state = self.player._attr_playback_state
        self.queues.on_player_update(self.player, {})

    async def poll(self, report=None):
        # The same fixture also runs the unchanged .16 counterexample. The old
        # provider has no lifecycle module, so only the candidate gets its clock.
        flow_clock = (
            patch("music_assistant.providers.alexa.flow_state.time",
                  NS(monotonic=lambda: self.now, time=time.time))
            if importlib.util.find_spec("music_assistant.providers.alexa.flow_state")
            else nullcontext()
        )
        with (
            patch("music_assistant.providers.alexa.get_playback_state",
                  new_callable=AsyncMock, return_value=report) as request,
            flow_clock,
        ):
            await self.player.poll()
            return request

    def report(self, *, activity="PLAYING", offset=1000):
        return {
            "current": True, "playerId": "speaker",
            "streamKey": stream_key(self.player._last_stream_url, protocol_id="speaker", queue_id="speaker"),
            "offsetMs": offset, "ageSeconds": 0, "observedAt": time.time(),
            "reportId": "a" * 64, "activity": activity,
        }


class MissingFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_completed_flow_expires_without_device_commands_or_queue_completion(self):
        h = Harness()
        before = deepcopy(h.data)
        await h.poll()
        self.assertEqual(h.player.playback_state, PlaybackState.PLAYING)
        h.now = 44
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        h.now = 45
        await h.poll()
        self.assertEqual(h.player.playback_state, PlaybackState.IDLE)
        self.assertEqual(h.queue.state, PlaybackState.IDLE)
        self.assertIsNone(h.data.session_id)
        self.assertEqual(h.data.flow_state_unconfirmed, "session")
        self.assertIsNone(h.player._last_stream_url)
        self.assertIsNone(h.player._attr_current_media)
        self.assertEqual(h.data.items, before.items)
        self.assertEqual(h.data.userid, before.userid)
        self.assertEqual(h.data.playback_profile_known, before.playback_profile_known)
        self.assertEqual(h.queue.resume_pos, before.queue.resume_pos)
        self.assertEqual(h.queue.elapsed_time, before.queue.elapsed_time)
        self.assertFalse(h.queue.ended)
        h.queues._handle_playback_progress_report.assert_not_called()
        h.queues._handle_end_of_queue.assert_not_called()
        h.queues.mass.streams.audio_processing.clear.assert_called_once_with("speaker", "session")
        self.assertEqual(len(h.tasks), 1)  # Existing local audio cleanup only.
        second = await h.poll()
        second.assert_not_awaited()
        self.assertEqual(len(h.tasks), 1)

    async def test_a_flow_that_never_delivered_audio_gets_the_same_start_grace(self):
        h = Harness(delivered=False, elapsed=0)
        await h.poll()
        h.now = 44
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        h.now = 45
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.IDLE)

    async def test_socket_loss_mid_item_uses_a_conservative_full_item_bound(self):
        h = Harness(seconds=None, elapsed=0)
        h.data.flow_buffer_completed = h.data.flow_queue_exhausted = None
        await h.poll()
        self.assertGreaterEqual(h.player._missing_flow.deadline, 267)
        h.now = 45
        await h.poll()
        self.assertEqual(h.player.playback_state, PlaybackState.PLAYING)
        h.now = 269
        await h.poll()
        self.assertEqual(h.player.playback_state, PlaybackState.IDLE)

    async def test_generated_audio_waits_for_buffered_playout_plus_grace(self):
        h = Harness(seconds=300, elapsed=0)
        await h.poll()
        h.now = 60
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        h.now = 346
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.IDLE)

    async def test_an_open_connection_even_after_producer_eof_protects_playback(self):
        h = Harness()
        h.player.mass.streams._queue_stream_requests._open_streams = {"speaker": [("session", object())]}
        await h.poll()
        h.now = 9999
        await h.poll()
        self.assertIsNone(h.player._missing_flow)
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)

    async def test_reconnection_resets_absence_grace(self):
        h = Harness()
        await h.poll()
        h.now = 44
        h.player.mass.streams._queue_stream_requests._open_streams = {"speaker": [("session", object())]}
        await h.poll()
        h.player.mass.streams._queue_stream_requests._open_streams = {}
        h.now = 46
        await h.poll()
        self.assertGreater(h.player._missing_flow.deadline, 90)
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)

    async def test_fresh_matching_echo_playing_report_protects_buffered_playback(self):
        h = Harness()
        await h.poll()
        h.now = 100
        await h.poll(h.report())
        self.assertIsNone(h.player._missing_flow)
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        self.assertEqual(h.player._attr_elapsed_time, 1)

    async def test_matching_stopped_report_remains_a_reliable_pause(self):
        h = Harness()
        await h.poll()
        h.now = 100
        await h.poll(h.report(activity="STOPPED", offset=48000))
        self.assertEqual(h.player.playback_state, PlaybackState.PAUSED)
        self.assertTrue(h.player.paused_position_reliable)
        self.assertEqual(h.data.session_id, "session")

    async def test_missing_or_unrelated_feedback_is_not_accepted_as_a_playback_report(self):
        h = Harness()
        report = h.report()
        report["playerId"] = "other"
        await h.poll(report)
        self.assertIsNone(h.player._echo_reports.last_report)
        self.assertEqual(h.player._attr_elapsed_time, 200)
        self.assertIsNotNone(h.player._missing_flow)

    async def test_generation_media_and_same_session_producer_replacement_restart_grace(self):
        for change in ("command", "media", "log", "data"):
            with self.subTest(change=change):
                h = Harness()
                await h.poll()
                h.now = 46
                if change == "command":
                    with h.player._echo_reports.command():
                        pass
                elif change == "media":
                    h.player._attr_current_media = deepcopy(h.player._attr_current_media)
                elif change == "log":
                    h.data.flow_mode_stream_log = deepcopy(h.data.flow_mode_stream_log)
                else:
                    h.data = deepcopy(h.data)
                    h.queues._queue_data["speaker"] = h.data
                await h.poll()
                self.assertEqual(h.player.playback_state, PlaybackState.PLAYING)
                self.assertGreater(h.player._missing_flow.deadline, 90)

    async def test_new_session_old_url_and_replaced_player_cannot_be_withdrawn(self):
        for change in ("session", "player"):
            with self.subTest(change=change):
                h = Harness()
                await h.poll()
                h.now = 100
                if change == "session":
                    h.data.session_id = "new-session"
                else:
                    h.queues.mass.players.get_player.return_value = object()
                await h.poll()
                self.assertIsNone(h.player._missing_flow)
                self.assertEqual(h.queue.state, PlaybackState.PLAYING)

    async def test_groups_foreign_sources_and_in_progress_actions_are_untouched(self):
        changes = (
            ("active_group", "group"), ("synced_to", "leader"),
            ("group_members", ["member"]), ("active_source", "other"),
        )
        for name, value in changes:
            with self.subTest(name=name):
                h = Harness()
                setattr(h.player._state, name, value)
                await h.poll()
                self.assertIsNone(h.player._missing_flow)
        for name, value in (
            ("transitioning", True), ("play_action_refcount", 1),
            ("profile_committing", True),
        ):
            with self.subTest(name=name):
                h = Harness()
                setattr(h.data, name, value)
                await h.poll()
                self.assertIsNone(h.player._missing_flow)
        h = Harness()
        h.player._attr_current_media.source_id = "external-native-source"
        await h.poll()
        self.assertIsNone(h.player._missing_flow)

    async def test_announcement_in_progress_pauses_and_idle_never_expire(self):
        for mode in ("announcement", "clip", "paused", "idle"):
            with self.subTest(mode=mode):
                h = Harness()
                await h.poll()
                h.now = 100
                if mode == "announcement":
                    h.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS] = True
                elif mode == "clip":
                    h.player._attr_current_media.media_type = MediaType.ANNOUNCEMENT
                elif mode == "paused":
                    h.player._attr_playback_state = PlaybackState.PAUSED
                    h.player._state.playback_state = PlaybackState.PAUSED
                else:
                    h.player._attr_playback_state = PlaybackState.IDLE
                    h.player._state.playback_state = PlaybackState.IDLE
                await h.poll()
                self.assertIsNotNone(h.data.session_id)
                self.assertIsNone(h.data.flow_state_unconfirmed)

    async def test_unknown_live_duration_or_missing_transport_registry_is_not_guessed(self):
        for mode in ("live", "registry", "invalid-log"):
            with self.subTest(mode=mode):
                h = Harness(seconds=None)
                if mode == "live":
                    h.item.duration = None
                elif mode == "registry":
                    del h.player.mass.streams._queue_stream_requests._open_streams
                else:
                    h.data.flow_mode_stream_log[0].seconds_streamed = float("nan")
                await h.poll()
                self.assertIsNone(h.player._missing_flow)

    async def test_invalid_values_do_not_create_deadlines_or_raise(self):
        for value in (True, -1, float("inf"), float("nan"), 10**10000, "60"):
            with self.subTest(type=type(value).__name__):
                h = Harness(seconds=value)
                await h.poll()
                self.assertIsNone(h.player._missing_flow)

    async def test_a_slowed_partial_book_gets_a_larger_bound_and_is_not_marked_played(self):
        h = Harness(seconds=None, elapsed=0)
        h.item.extra_attributes["playback_speed"] = 0.5
        await h.poll()
        self.assertGreater(h.player._missing_flow.deadline, 490)
        h.now = 300
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        h.now = 492
        await h.poll()
        h.queues._handle_playback_progress_report.assert_not_called()
        h.queues._handle_end_of_queue.assert_not_called()

    async def test_absence_is_reset_if_a_position_correction_moves_backwards(self):
        h = Harness()
        await h.poll()
        h.now = 100
        h.player._attr_elapsed_time = 0
        h.player._attr_elapsed_time_last_updated = time.time()
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        self.assertGreater(h.player._missing_flow.deadline, 260)

    async def test_a_newer_stream_in_the_same_queue_is_not_retired_by_old_grace(self):
        h = Harness()
        await h.poll()
        h.now = 100
        h.data.session_id = "next"
        h.player._last_stream_url = h.player._last_stream_url.replace("/session/", "/next/")
        h.player._attr_current_media = deepcopy(h.player._attr_current_media)
        await h.poll()
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)
        self.assertEqual(h.data.session_id, "next")
        self.assertGreater(h.player._missing_flow.deadline, 140)

    async def test_fault_marker_is_runtime_only_and_does_not_leak_into_saved_profiles(self):
        h = Harness()
        before = h.data.to_cache()
        await h.poll()
        h.now = 100
        await h.poll()
        after = h.data.to_cache()
        self.assertNotIn("flow_state_unconfirmed", after)
        self.assertEqual(after["userid"], before["userid"])
        self.assertEqual(after["playback_profile_known"], before["playback_profile_known"])

    async def test_unconfirmed_first_start_does_not_publish_repeated_idle_updates(self):
        h = Harness(delivered=False)
        h.data.prev_state = None
        await h.poll()
        h.now = 100
        await h.poll()
        h.publish()
        h.publish()
        h.queues.signal_update.assert_called_once()

    async def test_pending_flow_completion_and_old_recovery_cannot_restart_retired_session(self):
        h = Harness()
        pending = []
        h.queues.mass.create_task = lambda coroutine, **_kwargs: pending.append(coroutine)
        h.queues.get_next_item = Mock(return_value=object())
        h.queues.play_index = AsyncMock()
        h.queues.resume = AsyncMock()
        h.queues.queue_buffer_completed("speaker", True)
        waiter = pending.pop()
        await h.poll()
        h.now = 100
        await h.poll()
        with patch("music_assistant.controllers.player_queues.controller.asyncio.sleep",
                   new_callable=AsyncMock):
            await waiter
        self.assertFalse(h.queues._lost_flow_stream_restartable("speaker", "session"))
        h.queues.play_index.assert_not_awaited()
        h.queues.resume.assert_not_awaited()
        for coroutine in pending:
            coroutine.close()

    async def test_a_new_explicit_play_resets_the_runtime_fault_before_loading(self):
        h = Harness()
        h.data.flow_state_unconfirmed = "previous-failure"
        h.queues.mass.cancel_timer = Mock()
        h.queues._set_transitioning = Mock()
        h.queues.mass.streams.audio = NS(clear_crossfade_handover=Mock(), briefings=NS(cancel_queue=Mock()))
        h.queues.mass.streams.audio_processing.start_session = Mock()
        h.queues._get_resume_position = AsyncMock(return_value=0)
        h.queues._load_item = AsyncMock(side_effect=RuntimeError("offline test boundary"))
        with self.assertRaisesRegex(RuntimeError, "offline test boundary"):
            await h.queues._play_index("speaker", 0, None, False)
        self.assertIsNone(h.data.flow_state_unconfirmed)
        h.queues._load_item.assert_awaited_once()
        # No fake device-control API is supplied: this test stops before dispatch.

    async def test_other_streams_do_not_vouch_for_this_session(self):
        h = Harness()
        h.player.mass.streams._queue_stream_requests._open_streams = {"speaker": [("old", object())]}
        await h.poll()
        self.assertIsNotNone(h.player._missing_flow)

    async def test_queue_metadata_updates_do_not_restart_or_credit_retired_session(self):
        h = Harness()
        await h.poll()
        h.now = 100
        await h.poll()
        for _ in range(3):
            h.publish()
        self.assertEqual(h.queues.signal_update.call_count, 1)
        h.queues._handle_playback_progress_report.assert_not_called()
        h.queues._handle_end_of_queue.assert_not_called()
        self.assertEqual(len(h.tasks), 1)

    async def test_generation_change_during_companion_request_cannot_retire_new_playback(self):
        h = Harness()
        await h.poll()
        h.now = 100

        async def command(*_args):
            with h.player._echo_reports.command():
                h.player._attr_current_media = deepcopy(h.player._attr_current_media)
            return None

        with (
            patch("music_assistant.providers.alexa.get_playback_state", side_effect=command),
            patch("music_assistant.providers.alexa.flow_state.time",
                  NS(monotonic=lambda: h.now, time=time.time)),
        ):
            await h.player.poll()
        self.assertIsNone(h.player._missing_flow)
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)

    def test_cleanup_requires_the_same_url_even_with_an_unchanged_generation(self):
        from music_assistant.providers.alexa.flow_state import reconcile_missing_flow

        h = Harness()
        self.assertFalse(reconcile_missing_flow(h.player, 0, "https://example.test/unrelated"))
        self.assertEqual(h.queue.state, PlaybackState.PLAYING)


if __name__ == "__main__":
    unittest.main()

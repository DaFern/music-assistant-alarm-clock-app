"""Announcement lifecycle regressions using packaged Alexa/queue methods and fake I/O."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace as NS
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from music_assistant.constants import ATTR_ANNOUNCEMENT_IN_PROGRESS
from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant.controllers.player_queues.state import PlayerQueueData
from music_assistant.controllers.players.announcements import AnnouncementsMixin
from music_assistant.models.player_protocol import PlayerProtocol
from music_assistant.providers.alexa import AlexaPlayer
from music_assistant.providers.alexa.echo_state import EchoPlaybackState, stream_key
from music_assistant_models.constants import PLAYER_CONTROL_NONE
from music_assistant_models.enums import MediaType, PlaybackState, PlayerType
from music_assistant_models.player import PlayerMedia
from music_assistant_models.player_queue import PlayerQueue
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
    power_control = volume_control = PLAYER_CONTROL_NONE
    powered = volume_muted = False
    group_members = ()
    active_source = "speaker"

    def resolve_output_protocol(self):
        return self


class Harness(AnnouncementsMixin):
    """Keep the real fallback/restore code; fake clocks, rendering and device traffic."""

    def __init__(self, initial=PlaybackState.IDLE):
        self.logger = Mock()
        self.render = NS(
            wait_ready=AsyncMock(return_value=True),
            wait_finished=AsyncMock(return_value=2.0),
        )
        self.mass = NS(
            streams=NS(
                announcement_renderer=NS(
                    register=Mock(return_value=self.render),
                    unregister=AsyncMock(),
                    get=Mock(return_value=self.render),
                ),
                resolve_stream_url=AsyncMock(return_value="https://example.test/announcement/clip.mp3"),
                get_announcement_url=Mock(return_value="https://example.test/announcement/clip.mp3"),
                is_smart_fades_active=Mock(return_value=False),
            ),
        )
        self.api = NS(run_custom=AsyncMock())
        provider = NS(
            mass=self.mass,
            login=Mock(),
            config=NS(get_value=Mock(return_value="en-US")),
            get_intent_utterance=AsyncMock(return_value="stop"),
        )
        self.player = player = EchoFixture.__new__(EchoFixture)
        player._provider = provider
        player.mass = self.mass
        player.logger = self.logger
        player._player = player
        player._protocol_id = "speaker"
        player._playback_generation = 0
        player._missing_flow = None
        player._read_volume = AsyncMock()
        player.attached_protocols = {"speaker": player}
        player.device = NS()
        player._skill_request_lock = asyncio.Lock()
        player._extra_data = {}
        player._echo_reports = EchoPlaybackState()
        player._last_stream_url = "https://example.test/flow/old/speaker/track/speaker.mp3"
        player._last_meta_checksum = "previous-metadata"
        player._attr_playback_state = initial
        player._attr_current_media = None
        player._attr_elapsed_time = 48
        player._attr_elapsed_time_last_updated = time.time() - 31 * 3600
        player._state = NS(
            type=PlayerType.PLAYER,
            playback_state=initial,
            power_control=PLAYER_CONTROL_NONE,
            powered=False,
            synced_to=None,
            active_group=None,
            active_source="speaker",
            current_media=PlayerMedia(uri="library://track/1", title="Previous track"),
            name="Speaker",
            available=True,
        )
        item = QueueItem("speaker", "item", "Previous track", 199)
        queue = PlayerQueue(
            queue_id="speaker", active=True, display_name="Speaker", available=True,
            items=1, state=initial, current_index=0, current_item=item,
            elapsed_time=48, elapsed_time_last_updated=player._attr_elapsed_time_last_updated,
            resume_pos=48,
        )
        self.queue_data = PlayerQueueData(
            queue=queue, items=[item], userid="owner-a", playback_profile_known=True,
        )
        self.queues = ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.mass = self.mass
        self.mass.player_queues = ctrl
        ctrl.release_after_announcement = Mock()
        self.mass.players = NS(get_player=Mock(return_value=player), get_playback_protocol=Mock(return_value=player))
        ctrl._queue_data = {"speaker": self.queue_data}
        ctrl._chapters = NS(observe=Mock())
        ctrl.get = lambda queue_id: queue if queue_id == "speaker" else None
        ctrl.is_smart_shuffle_active = Mock(return_value=False)
        # A one-off clip is not a matching queue flow. Keep the real tracker's
        # state reconciliation before its media-index/timing early return.
        ctrl._update_current_index_from_player = Mock(return_value=False)
        player.update_state = Mock(side_effect=self.publish)
        self._resolve_ready_announce_player = AsyncMock(return_value=None)
        self._prepare_for_announcement = AsyncMock(side_effect=self.prepare)
        self._wait_for_playback_state = AsyncMock()
        self._handle_cmd_resume = AsyncMock(side_effect=self.resume)
        self._handle_cmd_stop = AsyncMock()
        self._handle_cmd_power = AsyncMock()
        self._handle_cmd_volume_set = AsyncMock()
        self.get_player = Mock(return_value=player)
        self.cmd_set_members = AsyncMock()
        self.cmd_play = AsyncMock()
        self.dispatched = []

    def publish(self):
        self.player._state.playback_state = self.player._attr_playback_state
        self.queues.on_player_update(self.player, {})

    async def prepare(self, *_args, **_kwargs):
        self.player._attr_playback_state = PlaybackState.IDLE
        self.player._attr_current_media = None
        self.publish()

    async def resume(self, *_args, **_kwargs):
        with self.player._echo_reports.command():
            self.player._attr_current_media = PlayerMedia(
                uri="library://track/1", title="Resumed track",
            )
            self.player._last_stream_url = "https://example.test/flow/new/track/speaker/track.mp3"
            self.player._attr_playback_state = PlaybackState.PLAYING
            self.publish()

    async def _handle_play_media(self, _player_id, media):
        self.dispatched.append(media)
        await self.player.play_media(media)

    async def run(self):
        with (
            patch("music_assistant.providers.alexa.AlexaAPI", return_value=self.api),
            patch("music_assistant.providers.alexa.api_request", new_callable=AsyncMock, return_value="{}") as request,
            patch("music_assistant.controllers.players.announcements.asyncio.sleep", new_callable=AsyncMock),
        ):
            await self._run_announcement(
                self.player,
                {"announcement_url": "https://example.test/tts.mp3", "pre_announce": False},
                None,
            )
            return request


class AnnouncementStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_idle_announcement_does_not_restart_the_old_queue_clock(self):
        host = Harness()
        before = deepcopy(host.queue_data)
        request = await host.run()
        host.publish()  # The player's normal post-announcement update/tick.
        self.assertEqual(host.player.playback_state, PlaybackState.IDLE)
        self.assertEqual(host.queue_data.queue.state, PlaybackState.IDLE)
        self.assertEqual(host.queue_data.queue.corrected_elapsed_time, 48)
        self.assertIsNone(host.player.current_media)
        self.assertIsNone(host.player._last_stream_url)
        self.assertEqual(host.queue_data.items, before.items)
        self.assertEqual(host.queue_data.userid, before.userid)
        self.assertEqual(host.queue_data.queue.resume_pos, before.queue.resume_pos)
        self.assertEqual(host.queue_data.queue.current_item, before.queue.current_item)
        host._handle_cmd_stop.assert_not_awaited()
        host._handle_cmd_resume.assert_not_awaited()
        self.assertEqual(host.api.run_custom.await_count, 1)
        self.assertEqual(request.await_count, 1)
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        self.assertFalse(host.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])

    async def test_completion_is_published_after_announcement_suppression_is_cleared(self):
        host = Harness()
        callback = host.player.on_announcement_finished
        flags = []

        def complete(media):
            flags.append(host.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])
            callback(media)

        host.player.on_announcement_finished = Mock(side_effect=complete)
        await host.run()
        self.assertEqual(flags, [False])
        self.assertEqual(host.queue_data.queue.state, PlaybackState.IDLE)

    async def test_resumed_music_and_its_new_stream_remain_untouched(self):
        host = Harness(PlaybackState.PLAYING)
        await host.run()
        host._handle_cmd_resume.assert_awaited_once()
        self.assertEqual(host.player.playback_state, PlaybackState.PLAYING)
        self.assertEqual(host.player.current_media.title, "Resumed track")
        self.assertIn("/flow/new/", host.player._last_stream_url)
        host._handle_cmd_stop.assert_not_awaited()

    async def test_paused_queue_is_not_resumed_and_its_parked_position_is_preserved(self):
        host = Harness(PlaybackState.PAUSED)
        before = deepcopy(host.queue_data)
        await host.run()
        host.publish()
        host._handle_cmd_resume.assert_not_awaited()
        self.assertEqual(host.queue_data.queue.state, PlaybackState.IDLE)
        self.assertEqual(host.queue_data.queue.resume_pos, before.queue.resume_pos)
        self.assertEqual(host.queue_data.queue.elapsed_time, before.queue.elapsed_time)
        self.assertEqual(host.queue_data.userid, before.userid)

    async def test_new_playback_taking_over_before_cleanup_is_not_cleared(self):
        host = Harness()
        replacement = PlayerMedia(uri="external://native", title="New native content")

        async def wait(_player, wanted_state, *_args, **_kwargs):
            if wanted_state == PlaybackState.IDLE:
                host.player._attr_current_media = replacement
                host.player._last_stream_url = "https://example.test/new-session"
                host.player._attr_playback_state = PlaybackState.PLAYING
                host.publish()

        host._wait_for_playback_state.side_effect = wait
        await host.run()
        self.assertIs(host.player.current_media, replacement)
        self.assertEqual(host.player._last_stream_url, "https://example.test/new-session")
        self.assertEqual(host.player.playback_state, PlaybackState.PLAYING)
        host._handle_cmd_stop.assert_not_awaited()

    async def test_new_announcement_object_with_the_same_uri_is_not_cleared(self):
        host = Harness()
        replacement = None

        async def wait(_player, wanted_state, *_args, **_kwargs):
            nonlocal replacement
            if wanted_state == PlaybackState.IDLE:
                replacement = deepcopy(host.player.current_media)
                host.player._attr_current_media = replacement

        host._wait_for_playback_state.side_effect = wait
        await host.run()
        self.assertIs(host.player.current_media, replacement)
        self.assertEqual(host.player.playback_state, PlaybackState.PLAYING)
        self.assertIsNotNone(host.player._last_stream_url)

    async def test_cancellation_clears_only_the_clip_and_releases_the_renderer(self):
        host = Harness()

        async def wait(_player, wanted_state, *_args, **_kwargs):
            if wanted_state == PlaybackState.IDLE:
                raise asyncio.CancelledError()

        host._wait_for_playback_state.side_effect = wait
        with self.assertRaises(asyncio.CancelledError):
            await host.run()
        host.publish()
        self.assertEqual(host.player.playback_state, PlaybackState.IDLE)
        self.assertEqual(host.queue_data.queue.corrected_elapsed_time, 48)
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        host._handle_cmd_stop.assert_not_awaited()
        self.assertFalse(host.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])

    async def test_failed_clip_dispatch_propagates_without_manufacturing_playback(self):
        host = Harness()
        async def fail(_player_id, _media):
            raise RuntimeError("dispatch failed")

        host._handle_play_media = AsyncMock(side_effect=fail)
        with self.assertRaisesRegex(RuntimeError, "dispatch failed"):
            await host.run()
        self.assertEqual(host.player.playback_state, PlaybackState.IDLE)
        self.assertIsNone(host.player.current_media)
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        host._handle_cmd_resume.assert_not_awaited()
        host._handle_cmd_stop.assert_not_awaited()

    async def test_native_announcements_do_not_receive_fallback_completion(self):
        host = Harness()
        host._resolve_ready_announce_player.return_value = host.player
        host._play_native_announcement = AsyncMock()
        host.player.on_announcement_finished = Mock()
        await host.run()
        host._play_native_announcement.assert_awaited_once()
        host.player.on_announcement_finished.assert_not_called()
        self.assertEqual(host.dispatched, [])
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()

    async def test_group_fanout_does_not_receive_a_phantom_fallback_completion(self):
        host = Harness()
        host.player._state.type = PlayerType.GROUP
        host._members_announcing_in_step = Mock(return_value=[host.player])
        host._announce_through_members = AsyncMock(return_value=True)
        host.iter_group_members = Mock(return_value=[])
        host.player.on_announcement_finished = Mock()
        await host.run()
        host.player.on_announcement_finished.assert_not_called()
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()

    async def test_duplicate_completion_and_later_polls_do_not_send_commands(self):
        host = Harness()
        await host.run()
        count = host.player.update_state.call_count
        host.player.on_announcement_finished(host.dispatched[0])
        with patch("music_assistant.providers.alexa.get_playback_state", new_callable=AsyncMock) as read:
            await host.player.poll()
        read.assert_not_awaited()
        self.assertEqual(host.player.update_state.call_count, count)
        self.assertEqual(host.api.run_custom.await_count, 1)
        host._handle_cmd_stop.assert_not_awaited()

    async def test_old_in_flight_flow_report_is_invalidated_by_completion(self):
        host = Harness()
        flow = host.player._last_stream_url
        capture = {}

        async def wait(_player, wanted_state, *_args, **_kwargs):
            if wanted_state == PlaybackState.IDLE:
                capture["generation"] = host.player._echo_reports.generation

        host._wait_for_playback_state.side_effect = wait
        await host.run()
        report = {
            "current": True, "playerId": "speaker", "streamKey": stream_key(flow, protocol_id="speaker", queue_id="speaker"),
            "offsetMs": 1000, "ageSeconds": 0, "observedAt": time.time(),
            "reportId": "a" * 64, "activity": "PLAYING",
        }
        self.assertIsNotNone(report["streamKey"])
        self.assertNotEqual(capture["generation"], host.player._echo_reports.generation)
        self.assertIsNone(host.player._echo_reports.select(
            report, player_id="speaker", protocol_id="speaker", expected_url=flow, current_url=flow,
            generation=capture["generation"], requested_at=time.time() + 1,
            current_state=PlaybackState.PLAYING,
        ))

    async def test_non_announcement_media_and_other_providers_keep_their_state(self):
        host = Harness(PlaybackState.PLAYING)
        music = PlayerMedia(uri="library://track/1", media_type=MediaType.TRACK)
        host.player._attr_current_media = music
        before = host.player._last_stream_url
        host.player.on_announcement_finished(music)
        self.assertIs(host.player.current_media, music)
        self.assertEqual(host.player._last_stream_url, before)
        host.player.update_state.assert_not_called()
        clip = PlayerMedia(uri="clip", media_type=MediaType.ANNOUNCEMENT)
        host.player._attr_current_media = clip
        PlayerProtocol.on_announcement_finished(host.player, clip)
        self.assertIs(host.player.current_media, clip)
        self.assertEqual(host.player.playback_state, PlaybackState.PLAYING)

    async def test_renderer_is_released_if_a_provider_completion_hook_raises(self):
        host = Harness()
        host.player.on_announcement_finished = Mock(side_effect=RuntimeError("cleanup failed"))
        with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
            await host.run()
        host.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        self.assertFalse(host.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])


if __name__ == "__main__":
    unittest.main()

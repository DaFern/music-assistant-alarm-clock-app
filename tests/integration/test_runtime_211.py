"""Exercise the installed 2.11 overlay, with no device or provider I/O."""

from datetime import UTC, datetime
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, Mock

from music_assistant_models.enums import MediaType, PlaybackState
from music_assistant_models.errors import LoginFailed, MediaNotFoundError, ResourceTemporarilyUnavailable
from music_assistant_models.media_items import Track
from music_assistant_models.player_queue import PlayerQueue

from music_assistant.controllers.config.autoplay import AutoplayEditor, save_autoplay_edit
from music_assistant.controllers.player_queues.autoplay_filters import SourceFilters, autoplay_profile
from music_assistant.controllers.player_queues.controller import PlayerQueuesController, _AlarmLoadFailure
from music_assistant.controllers.player_queues.helpers import build_queue_item
from music_assistant.controllers.player_queues.state import PlayerQueueData
from music_assistant.controllers.streams.source_selection import SourceSelection
from music_assistant.providers.alexa import AlexaPlayer
from music_assistant.providers.alexa.echo_state import EchoPlaybackState, stream_key
from music_assistant.providers.alexa.flow_state import reconcile_missing_flow


class RuntimeTests(IsolatedAsyncioTestCase):
    async def test_explicit_button_updates_installed_queues_and_skips_guarded_song(self):
        ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.mass = MagicMock()
        saved = {}
        ctrl.mass.config.get.side_effect = saved.get
        ctrl.mass.config.set.side_effect = lambda key, value, **_: saved.update({key: value})
        ctrl._queue_data = {}
        ctrl._check_player_permission = Mock()
        ctrl._handle_stop = AsyncMock()
        ctrl._play_index = AsyncMock()
        ctrl._managed_pool = Mock()
        ctrl.is_smart_shuffle_active = Mock(return_value=False)
        ctrl._locked_index = Mock(return_value=0)
        ctrl._schedule_queue_save = Mock()
        for key in ("car", "home"):
            queue = PlayerQueue(queue_id=key, active=True, display_name=key, available=True, items=2)
            items = [build_queue_item(key, Track(item_id=str(i), name="Song", provider="library",
                                                provider_mappings=set()), userid=None) for i in range(2)]
            queue.current_index, queue.current_item = 0, items[0]
            queue.state = PlaybackState.PLAYING
            ctrl._queue_data[key] = PlayerQueueData(queue=queue, items=items)
            ctrl.signal_update(key)
            self.assertEqual(queue.extra_attributes["current_explicit"], "unmarked")
        car, home = ctrl._queue_data.values()
        car.queue.flow_mode = car.queue.crossfade_enabled = True
        car.queue.index_in_buffer = 0
        car.queue.next_item = car.items[1]
        ctrl.release_unneeded_audio = Mock()
        await ctrl.set_family_mode("car", True)
        ctrl._handle_stop.assert_not_awaited()
        ctrl._play_index.assert_not_awaited()
        self.assertTrue(car.queue.to_dict()["extra_attributes"]["family_mode"])
        await ctrl.mark_explicit("home", home.items[0].queue_item_id, True)
        ctrl._handle_stop.assert_awaited_once_with("car", keep_sleep_timer=True)
        ctrl._play_index.assert_awaited_once_with("car", car.items[1].queue_item_id, 0, False)
        self.assertEqual(home.queue.to_dict()["extra_attributes"]["current_explicit"], "manual")
        self.assertEqual(car.queue.to_dict()["extra_attributes"]["current_explicit"], "manual")
        await ctrl.mark_explicit("home", home.items[0].queue_item_id, False)
        self.assertEqual(car.queue.extra_attributes["current_explicit"], "unmarked")

    async def test_family_mode_skips_flagged_listings_only_on_selected_queue(self):
        ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.mass = MagicMock()
        ctrl._queue_data = {}
        ctrl._check_player_permission = Mock()
        ctrl.signal_update = Mock()
        ctrl._handle_stop = AsyncMock()
        ctrl._play_index = AsyncMock()
        ctrl.update_next_item_on_player = Mock()
        ctrl.release_unneeded_audio = Mock()
        for key in ("car", "home"):
            queue = PlayerQueue(queue_id=key, active=True, display_name=key, available=True, items=3)
            tracks = [Track(item_id=str(i), name=str(i), provider="library",
                            provider_mappings=set()) for i in range(3)]
            tracks[0].metadata.explicit = True
            tracks[1].metadata.lrc_lyrics = "[00:00.00]Shit!"
            items = [build_queue_item(key, track, userid=None) for track in tracks]
            queue.current_index, queue.current_item = 0, items[0]
            queue.state = PlaybackState.PLAYING
            ctrl._queue_data[key] = PlayerQueueData(queue=queue, items=items)
        car, home = ctrl._queue_data.values()
        await ctrl.set_family_mode("car", True)
        ctrl._check_player_permission.assert_called_once_with("car")
        ctrl._handle_stop.assert_awaited_once()
        ctrl._play_index.assert_awaited_once_with("car", car.items[2].queue_item_id, 0, False)
        self.assertIs(ctrl.get_next_item("home", 0), home.items[1])
        await ctrl.set_family_mode("car", False)
        self.assertIs(ctrl.get_next_item("car", 0), car.items[1])

    def test_picker_values_filter_only_the_selected_owner_after_a_source_rename(self):
        users = {uid: NS(user_id=uid, username=name) for uid, name in (("1", "alpha"), ("2", "beta"))}
        editor = AutoplayEditor(users, "1", {"p1": "Old name", "p2": "Holiday, music"})
        storage = {}
        legacy = {"autoplay_filters_enabled": True, "autoplay_filter_users": "alpha, beta",
                  "autoplay_excluded_sources": "p2"}
        mass = NS(config=NS(get=storage.get, get_raw_core_config_value=lambda _, key: legacy.get(key),
                            set=lambda key, value, immediate: storage.update({key: value})))
        changes = {
            "autoplay_excluded_sources": ["p1"], "autoplay_seasonal_sources": ["p1", "p2"],
            "autoplay_season_start": "11-05", "autoplay_season_end": "12-30",
            "autoplay_season_timezone": "UTC", "autoplay_season_interval": 4,
        }
        submitted = {"autoplay_profile:2:" + key: value for key, value in changes.items()}
        save_autoplay_edit(mass, *editor.extract_edit(mass, submitted))
        self.assertEqual(submitted, {})
        self.assertEqual(set(storage), {"autoplay_profiles/2"})
        users["2"].username = "renamed"
        names = {"p1": "New name", "p2": "Holiday, music"}
        now = datetime(2026, 12, 1, tzinfo=UTC)
        owner = SourceFilters.from_profile(autoplay_profile(mass, users["2"]), names, now)
        self.assertEqual(owner.kind(["p1"]), "excluded")
        self.assertEqual(owner.kind(["p2"]), "seasonal")
        self.assertEqual(owner.interval, 4)
        save_autoplay_edit(mass, *editor.extract_edit(mass, {
            "autoplay_profile:2:autoplay_season_dynamic": True,
            "autoplay_profile:2:autoplay_season_interval_start": 13,
            "autoplay_profile:2:autoplay_season_interval_end": 2,
        }))
        profile = autoplay_profile(mass, users["2"])
        self.assertEqual(SourceFilters.from_profile(profile, names, now).interval, 8)
        self.assertEqual(profile["autoplay_season_interval"], 4)
        self.assertFalse(autoplay_profile(mass, users["1"])["autoplay_season_dynamic"])
        other = SourceFilters.from_profile(autoplay_profile(mass, users["1"]), names, now)
        self.assertEqual(other.kind(["p1"]), "normal")
        self.assertEqual(other.kind(["p2"]), "excluded")

    async def test_idle_alarm_load_failure_precedes_volume_and_playback(self):
        controller = MagicMock()
        data = NS(queue=NS(ended=False), session_id="alarm-session")
        controller._queue_data = {"speaker": data}
        controller._open_session.return_value = data.session_id
        controller.get_item.return_value = NS(available=True, media_item=None)
        for error in (MediaNotFoundError("private detail"), TimeoutError("private detail")):
            controller._load_item = AsyncMock(side_effect=error)
            expected = TimeoutError if isinstance(error, TimeoutError) else _AlarmLoadFailure
            with self.assertRaises(expected) as caught:
                await PlayerQueuesController._play_index(
                    controller, "speaker", 0, 0, False, idle_alarm=True,
                    briefing_owner={"run_id": "alarm"},
                )
            if expected is _AlarmLoadFailure:
                self.assertEqual(str(caught.exception), "stream_unavailable")
            controller._end_session.assert_called_once_with(data, data.session_id)
            controller._end_session.reset_mock()
            controller._bind_briefing.assert_not_called()
            controller.mass.players.play_media.assert_not_called()
            controller._end_failed_start.assert_not_called()

    def test_flow_identity_includes_both_queue_and_protocol(self):
        url = "http://speaker/flow/session/queue/item/echo.mp3"
        identity = stream_key(url, protocol_id="echo", queue_id="queue")
        self.assertIsNotNone(identity)
        self.assertIsNone(stream_key(url, protocol_id="other", queue_id="queue"))
        self.assertIsNone(stream_key(url, protocol_id="echo", queue_id="other"))
        reports = EchoPlaybackState()
        report = dict(
            current=True, playerId="queue", streamKey=identity, offsetMs=5000,
            ageSeconds=1, observedAt=42, reportId="a" * 64, activity="STOPPED",
        )
        args = dict(
            player_id="queue", protocol_id="echo", expected_url=url, current_url=url,
            generation=reports.generation, requested_at=100, current_state=PlaybackState.PLAYING,
        )
        self.assertIsNone(reports.select({**report, "playerId": "other"}, **args))
        self.assertEqual(reports.select(report, **args)[:2], (PlaybackState.PAUSED, 5))
        self.assertIsNone(reports.select(report, **args))

    def test_announcement_completion_must_own_the_exact_media(self):
        clip = NS(media_type=MediaType.ANNOUNCEMENT)
        echo = NS(
            _attr_current_media=clip, _playback_generation=0,
            _echo_reports=EchoPlaybackState(), update_state=Mock(),
        )
        AlexaPlayer.on_announcement_finished(echo, NS(media_type=MediaType.ANNOUNCEMENT))
        echo.update_state.assert_not_called()
        AlexaPlayer.on_announcement_finished(echo, clip)
        self.assertIsNone(echo._attr_current_media)
        self.assertEqual(echo._attr_playback_state, PlaybackState.IDLE)
        echo.update_state.assert_called_once()

    def test_open_response_protects_flow_then_expired_lease_withdraws_only_its_session(self):
        url = "http://speaker/flow/session/queue/item/echo.mp3"
        state = NS(playback_state=PlaybackState.PLAYING, active_source="queue",
                   active_group=None, synced_to=None, group_members=[])
        owner = NS(state=state, player_id="queue", extra_data={})
        data = NS(
            queue=NS(active=True, ended=False, state=PlaybackState.PLAYING),
            session_id="session", transitioning=False, play_action_refcount=0,
            profile_committing=False, flow_audio_written_session=None, flow_mode_stream_log=[],
        )
        queues = Mock()
        queues.queue_data_or_none.return_value = data
        queues.mass.players.get_player.return_value = owner
        opened = {"queue": [("session", object())]}
        streams = NS(_queue_stream_requests=NS(_open_streams=opened))
        echo = NS(
            player=owner, protocol_id="echo", mass=NS(player_queues=queues, streams=streams),
            _echo_reports=EchoPlaybackState(), _last_stream_url=url,
            _attr_current_media=NS(media_type=MediaType.TRACK, source_id="queue"),
            _attr_playback_state=PlaybackState.PLAYING, corrected_elapsed_time=0,
            update_state=Mock(), logger=Mock(),
        )
        owner.resolve_output_protocol = lambda: echo
        self.assertFalse(reconcile_missing_flow(echo, 0, url))
        self.assertIsNone(echo._missing_flow)
        opened.clear()
        self.assertFalse(reconcile_missing_flow(echo, 0, url))
        echo._missing_flow.deadline = 0
        self.assertTrue(reconcile_missing_flow(echo, 0, url))
        queues._end_session.assert_called_once_with(data, "session")
        self.assertEqual(data.flow_state_unconfirmed, "session")
        self.assertEqual(echo._attr_playback_state, PlaybackState.IDLE)

    async def test_reauthorization_is_temporary_and_an_eligible_alternative_can_play(self):
        selection = SourceSelection(Mock(), Mock())
        error = LoginFailed("Reauthorize this profile")
        first = NS(get_stream_details=AsyncMock(side_effect=error))
        second = NS(get_stream_details=AsyncMock(return_value="stream"))
        mapping = NS(item_id="1")
        track = NS(media_type=MediaType.TRACK)
        with self.assertRaises(ResourceTemporarilyUnavailable) as caught:
            await selection.request_streamdetails([(mapping, first)], track)
        self.assertIs(caught.exception.__cause__, error)
        result = await selection.request_streamdetails([(mapping, first), (mapping, second)], track)
        self.assertEqual(result, "stream")
        selection.mass.music.mark_provider_mapping_unavailable.assert_not_called()

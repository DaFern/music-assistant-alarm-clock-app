"""Exercise real lock, queue-action and fallback announcement ordering under throttled I/O."""

import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from music_assistant.constants import ATTR_ANNOUNCEMENT_IN_PROGRESS
from music_assistant_models.enums import PlaybackState
from music_assistant_models.errors import InsufficientPermissions, PlayerCommandFailed, ResourceBusyError

from handoff_harness import Handoff


class HandoffRaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_throttled_older_announcement_cannot_stop_the_new_playlist(self):
        h = Handoff()
        result = await h.run_race()
        self.assertFalse(result["playlist_entered_while_older_held_lock"])
        self.assertFalse(result["late_stop_hit_new_music"])
        self.assertEqual(result["final_state"], "playing")
        self.assertEqual(result["final_media"], "New playlist")
        self.assertTrue(result["lock_released"])
        self.assertTrue(result["announcement_flag_cleared"])
        self.assertTrue(result["refcount_restored"])
        self.assertEqual(result["queue_owner"], "charlotte")
        self.assertEqual(result["parked_position"], 48)
        self.assertEqual(result["resume_position"], 48)
        self.assertEqual(result["queue_items"], 1)
        self.assertEqual(result["stop_commands"], 1)
        self.assertEqual(result["fake_http_attempts"], 7)
        self.assertEqual(len(result["retry_waits"]), 6)
        self.assertGreater(sum(result["retry_waits"]), 30)
        h.host._handle_cmd_resume.assert_not_awaited()
        h.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        self.assertLess(result["trace"].index("older stop accepted"),
                        result["trace"].index("playlist body entered"))

    async def test_expired_waiter_never_enters_queue_action_or_changes_the_owner(self):
        h = Handoff()
        h.lock.expire_all = True
        with h.io():
            older = asyncio.create_task(h.announcement())
            await asyncio.wait_for(h.old_stop_started.wait(), 2)
            try:
                with self.assertRaises(ResourceBusyError):
                    await h.queue_dispatch.request_playlist("speaker")
                self.assertNotIn("playlist body entered", h.trace)
                self.assertEqual(h.data.play_action_refcount, 0)
                h.queue_dispatch._chapters.note_action.assert_not_called()
                self.assertTrue(h.lock.locked())
            finally:
                h.release_old_stop.set()
                await older
        self.assertFalse(h.lock.locked())

    async def test_cancelling_a_waiting_playlist_does_not_cancel_the_older_holder(self):
        h = Handoff()
        with h.io():
            older = asyncio.create_task(h.announcement())
            await asyncio.wait_for(h.old_stop_started.wait(), 2)
            newer = asyncio.create_task(h.queue_dispatch.request_playlist("speaker"))
            await asyncio.wait_for(h.lock.second_wait.wait(), 3)
            newer.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await newer
            self.assertFalse(older.done())
            self.assertTrue(h.lock.locked())
            self.assertNotIn("playlist body entered", h.trace)
            h.release_old_stop.set()
            await older
        self.assertFalse(h.lock.locked())
        self.assertEqual(h.data.play_action_refcount, 0)

    async def test_real_announcement_cancellation_finishes_cleanup_before_queued_music(self):
        h = Handoff()
        with h.io():
            older = asyncio.create_task(h.announcement())
            await asyncio.wait_for(h.old_stop_started.wait(), 2)
            newer = asyncio.create_task(h.queue_dispatch.request_playlist("speaker"))
            await asyncio.wait_for(h.lock.second_wait.wait(), 3)
            older.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await older
            await newer
        self.assertIs(h.player.current_media, h.music)
        self.assertFalse(h.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])
        h.mass.streams.announcement_renderer.unregister.assert_awaited_once()
        self.assertFalse(h.lock.locked())

    async def test_a_real_user_pause_after_the_handoff_is_not_auto_resumed(self):
        h = Handoff()
        await h.run_race()
        with h.io():
            async with h.host.get_player_lock("speaker"):
                await h.player.pause()
        self.assertEqual(h.player.state.playback_state, PlaybackState.PAUSED)
        self.assertIs(h.player.current_media, h.music)
        h.host._handle_cmd_resume.assert_not_awaited()
        self.assertEqual(h.stop_count, 1)

    async def test_permission_denial_happens_without_dispatch_or_holder_cancellation(self):
        h = Handoff()
        denied = Mock(username="other-user", player_filter=["another-speaker"])
        with h.io(), patch(
            "music_assistant.controllers.players.base.get_current_user", return_value=denied
        ):
            with self.assertRaises(InsufficientPermissions):
                await h.host.play_media("speaker", h.music)
        self.assertEqual(h.stop_count, 0)
        self.assertNotIn("Amazon play-audio accepted", h.trace)
        h.mass.streams.resolve_stream_url.assert_not_awaited()

    async def test_failed_music_dispatch_does_not_resurrect_the_completed_announcement(self):
        h = Handoff()
        real_dispatch = h.host._handle_play_media

        async def fail_new_media(player_id, media):
            if media is h.music:
                raise PlayerCommandFailed("offline music dispatch failure")
            return await real_dispatch(player_id, media)

        h.host._handle_play_media = AsyncMock(side_effect=fail_new_media)
        with self.assertRaisesRegex(PlayerCommandFailed, "offline music dispatch failure"):
            await h.run_race()
        self.assertFalse(h.lock.locked())
        self.assertFalse(h.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS])
        self.assertEqual(h.data.play_action_refcount, 0)

    async def test_queued_playlist_waits_through_restoration_of_previously_playing_content(self):
        h = Handoff()
        h.player._attr_playback_state = PlaybackState.PLAYING
        h.publish()
        restore_started = asyncio.Event()
        release_restore = asyncio.Event()

        async def restore(*_args):
            h.trace.append("older restore started")
            restore_started.set()
            await release_restore.wait()
            h.player._attr_current_media = h.book
            h.player._attr_playback_state = PlaybackState.PLAYING
            h.publish()
            h.trace.append("older restore finished")

        h.host._handle_cmd_resume = AsyncMock(side_effect=restore)
        with h.io():
            older = asyncio.create_task(h.announcement())
            await asyncio.wait_for(h.old_stop_started.wait(), 2)
            newer = asyncio.create_task(h.queue_dispatch.request_playlist("speaker"))
            await asyncio.wait_for(h.lock.second_wait.wait(), 2)
            h.release_old_stop.set()
            await asyncio.wait_for(restore_started.wait(), 2)
            self.assertNotIn("playlist body entered", h.trace)
            self.assertTrue(h.lock.locked())
            release_restore.set()
            await asyncio.gather(older, newer)
        self.assertIs(h.player.current_media, h.music)
        self.assertLess(h.trace.index("older restore finished"), h.trace.index("playlist body entered"))


if __name__ == "__main__":
    unittest.main()

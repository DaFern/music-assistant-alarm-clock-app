"""Native Alexa serialization, bounded failure, cancellation and legacy behavior."""

import asyncio
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from music_assistant.controllers.players import locks as controller_module
from music_assistant.controllers.players.constants import PlayerLockPurpose
from music_assistant_models.enums import PlayerType
from music_assistant_models.errors import ResourceBusyError

from handoff_harness import BudgetLock, basic_controller, controlled_acquisition


class PlaybackLockTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_playback_times_out_busy_without_entering_or_releasing_foreign_lock(self):
        c = basic_controller()
        lock = BudgetLock(expire_all=True)
        await lock.inner.acquire()
        c._player_command_locks["playback_speaker"] = lock
        entered = False
        with controlled_acquisition():
            with self.assertRaises(ResourceBusyError) as caught:
                async with c.get_player_lock("speaker"):
                    entered = True
        self.assertFalse(entered)
        self.assertTrue(lock.locked())
        self.assertEqual(lock.attempts, [5, 115])
        self.assertIn("still busy", str(caught.exception))
        self.assertFalse(c._task_held_locks)
        lock.release()

    async def test_actual_asyncio_deadline_cancellation_fails_closed(self):
        c = basic_controller()
        lock = asyncio.Lock()
        await lock.acquire()
        c._player_command_locks["playback_speaker"] = lock
        budgets = []

        def deadline(seconds):
            budgets.append(seconds)
            return asyncio.timeout(0)

        proxy = NS(Lock=asyncio.Lock, current_task=asyncio.current_task, timeout=deadline)
        with patch.object(controller_module, "asyncio", proxy):
            with self.assertRaises(ResourceBusyError):
                async with c.get_player_lock("speaker"):
                    self.fail("Timed-out native command entered without lock")
        self.assertEqual(budgets, [5, 115])
        self.assertTrue(lock.locked())
        self.assertFalse(c._task_held_locks)
        self.assertFalse(lock._waiters)
        lock.release()

    async def test_reentrant_native_command_takes_only_one_lock(self):
        c = basic_controller()
        lock = BudgetLock(expire_all=True)
        c._player_command_locks["playback_speaker"] = lock
        with controlled_acquisition():
            async with c.get_player_lock("speaker"):
                self.assertTrue(lock.locked())
                async with c.get_player_lock("speaker"):
                    self.assertEqual(lock.attempts, [5])
                self.assertTrue(lock.locked())
        self.assertFalse(lock.locked())
        self.assertFalse(c._task_held_locks)

    async def test_exception_inside_owner_releases_only_its_lock_and_tracking(self):
        c = basic_controller()
        with controlled_acquisition():
            with self.assertRaisesRegex(RuntimeError, "owned failure"):
                async with c.get_player_lock("speaker"):
                    raise RuntimeError("owned failure")
        self.assertFalse(c._player_command_locks["playback_speaker"].locked())
        self.assertFalse(c._task_held_locks)

    async def test_cancellation_inside_owner_releases_its_lock(self):
        c = basic_controller()
        with controlled_acquisition():
            with self.assertRaises(asyncio.CancelledError):
                async with c.get_player_lock("speaker"):
                    raise asyncio.CancelledError()
        self.assertFalse(c._player_command_locks["playback_speaker"].locked())
        self.assertFalse(c._task_held_locks)

    async def test_other_providers_also_fail_closed(self):
        for domain in ("chromecast", "airplay", "sendspin", "universal_group"):
            with self.subTest(domain=domain):
                c = basic_controller(domain)
                lock = BudgetLock(expire_all=True)
                await lock.inner.acquire()
                c._player_command_locks["playback_speaker"] = lock
                entered = False
                with controlled_acquisition(), self.assertRaises(ResourceBusyError):
                    async with c.get_player_lock("speaker"):
                        entered = True
                self.assertFalse(entered)
                self.assertEqual(lock.attempts, [5, 115])
                self.assertTrue(lock.locked())
                self.assertFalse(c._task_held_locks)
                lock.release()

    async def test_native_volume_timeout_keeps_its_existing_purpose_policy(self):
        for purpose in (PlayerLockPurpose.VOLUME, PlayerLockPurpose.GROUP_VOLUME):
            with self.subTest(purpose=purpose):
                c = basic_controller()
                lock = BudgetLock(expire_all=True)
                await lock.inner.acquire()
                c._player_command_locks[f"{purpose.value}_speaker"] = lock
                entered = False
                with controlled_acquisition(), self.assertRaises(ResourceBusyError):
                    async with c.get_player_lock("speaker", purpose):
                        entered = True
                self.assertFalse(entered)
                self.assertEqual(lock.attempts, [5, 115])
                self.assertTrue(lock.locked())
                lock.release()

    async def test_volume_and_another_echo_are_not_blocked_by_one_playback_holder(self):
        c = basic_controller()
        c._players["other"] = NS(provider=NS(domain="alexa"))
        with controlled_acquisition():
            async with c.get_player_lock("speaker"):
                async with c.get_player_lock("speaker", PlayerLockPurpose.VOLUME):
                    async with c.get_player_lock("other"):
                        self.assertEqual(len(c._task_held_locks[asyncio.current_task()]), 3)
        self.assertFalse(c._task_held_locks)
        self.assertTrue(all(not lock.locked() for lock in c._player_command_locks.values()))

    async def test_provider_replacement_to_alexa_cannot_gain_the_old_unlocked_fallback(self):
        c = basic_controller("chromecast")
        lock = BudgetLock(expire_all=True)
        await lock.inner.acquire()
        c._player_command_locks["playback_speaker"] = lock
        lock.before_expiry = lambda: setattr(c._players["speaker"].provider, "domain", "alexa")
        with controlled_acquisition():
            with self.assertRaises(ResourceBusyError):
                async with c.get_player_lock("speaker"):
                    self.fail("Replacement Alexa player entered without ownership")
        self.assertEqual(lock.attempts, [5, 115])
        self.assertTrue(lock.locked())
        lock.release()

    async def test_removed_or_replaced_alexa_does_not_downgrade_a_strict_waiter(self):
        for replacement in (None, NS(name="Replacement", provider=NS(domain="chromecast"))):
            with self.subTest(replacement=replacement):
                c = basic_controller()
                lock = BudgetLock(expire_all=True)
                await lock.inner.acquire()
                c._player_command_locks["playback_speaker"] = lock
                lock.before_expiry = lambda: c._players.__setitem__("speaker", replacement)
                with controlled_acquisition():
                    with self.assertRaises(ResourceBusyError):
                        async with c.get_player_lock("speaker"):
                            self.fail("Strict waiter entered without ownership")
                self.assertEqual(lock.attempts, [5, 115])
                self.assertTrue(lock.locked())
                lock.release()

    async def test_group_parent_lock_is_released_if_native_member_times_out(self):
        c = basic_controller()
        c._players["speaker"].active_group = "parent"
        c._players["parent"] = NS(
            player_id="parent", type=PlayerType.GROUP, provider=NS(domain="universal_group"),
            state=NS(active_group=None, synced_to=None),
        )
        child = BudgetLock(expire_all=True)
        await child.inner.acquire()
        c._player_command_locks["playback_speaker"] = child
        with controlled_acquisition():
            with self.assertRaises(ResourceBusyError):
                async with c.get_group_and_player_lock("speaker"):
                    self.fail("Native member entered without ownership")
        self.assertTrue(child.locked())
        self.assertFalse(c._player_command_locks["playback_parent"].locked())
        self.assertFalse(c._task_held_locks)
        child.release()

    async def test_missing_player_also_fails_closed(self):
        c = basic_controller()
        c._players.clear()
        lock = BudgetLock(expire_all=True)
        await lock.inner.acquire()
        c._player_command_locks["playback_speaker"] = lock
        with controlled_acquisition(), self.assertRaises(ResourceBusyError):
            async with c.get_player_lock("speaker"):
                pass
        self.assertEqual(lock.attempts, [5, 115])
        self.assertTrue(lock.locked())
        lock.release()


if __name__ == "__main__":
    unittest.main()

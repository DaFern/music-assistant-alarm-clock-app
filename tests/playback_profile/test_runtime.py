"""Exercise playback attribution against the actual installed native image."""

import asyncio
import importlib.util
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        spec = importlib.util.find_spec("music_assistant")
        if spec is None or spec.origin is None:
            if os.environ.get("PLAYBACK_PROFILE_NATIVE_PROOF") == "1":
                self.fail("Native Music Assistant runtime is missing")
            self.skipTest("Requires the isolated native MA image")
        from music_assistant.constants import CONF_PLAYER_QUEUES
        from music_assistant.controllers.player_queues.controller import PlayerQueuesController
        from music_assistant.controllers.player_queues.state import PlayerQueueData
        from music_assistant.controllers.webserver.helpers.auth_middleware import (
            set_current_user, set_impersonated_user,
        )
        from music_assistant_models.auth import User
        from music_assistant_models.enums import PlaybackState, PlayerType, QueueOption
        from music_assistant.controllers.player_queues.media_resolver import ResolvedItem
        from music_assistant_models.player_queue import PlayerQueue
        from music_assistant_models.queue_item import QueueItem

        self.set_user = set_current_user
        self.set_impersonated = set_impersonated_user
        set_impersonated_user(None)
        self.owner = User(user_id="profile-a", username="profile-a", role="user", display_name="A")
        self.viewer = User(user_id="profile-b", username="profile-b", role="user", display_name="B")
        set_current_user(self.viewer)
        self.ctrl = ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.mass = MagicMock()
        self.library_guard = None
        ctrl.mass.config.get_raw_core_config_value.side_effect = (
            lambda domain, key, default=None: self.library_guard
            if (domain, key) == (CONF_PLAYER_QUEUES, "library_guard") else default
        )
        ctrl.logger = Mock()
        ctrl.mass.providers = []
        ctrl.mass.players.get_player = Mock(
            return_value=Mock(extra_data={}, offline_by_power_control=False, type=PlayerType.PLAYER)
        )
        ctrl.mass.players.get_group_and_player_lock = Mock(return_value=asyncio.Lock())
        ctrl.mass.webserver.auth.get_user = AsyncMock(
            side_effect=lambda uid: self.owner if uid == self.owner.user_id else self.viewer
        )
        ctrl.signal_update = Mock()
        ctrl.on_player_update = Mock()
        ctrl.play_index = AsyncMock()
        ctrl.get_next_item = Mock(return_value=None)
        ctrl.get_config_value = Mock(return_value=QueueOption.REPLACE.value)
        ctrl._chapters = Mock()
        ctrl._managed_pool = Mock()
        ctrl._managed_pool._materialized = {}
        ctrl._smart_shuffle = Mock()
        ctrl._smart_shuffle.is_enabled.return_value = False
        ctrl._media_resolver = Mock()
        ctrl._media_resolver._resolve_media_items = AsyncMock(
            side_effect=lambda item, *_args, **_kwargs: [ResolvedItem(item)]
        )
        current = QueueItem.from_media_item("q1", self.track("playing"))
        queue = PlayerQueue(
            queue_id="q1", active=True, available=True, display_name="Fixture",
            items=1, state=PlaybackState.PAUSED, current_index=0, current_item=current,
        )
        queue.extra_attributes["play_action_in_progress"] = False
        self.data = PlayerQueueData(
            queue=queue, items=[current], userid=self.owner.user_id, playback_profile_known=True,
            enqueued_media_items=[current.media_item], autoplay_override=False,
        )
        ctrl._queue_data = {"q1": self.data}

    async def asyncTearDown(self):
        if hasattr(self, "set_user"):
            self.set_user(None)
            self.set_impersonated(None)

    def track(self, item_id):
        from music_assistant_models.media_items import ProviderMapping, Track

        return Track(
            item_id=item_id, provider="test", name=item_id, duration=180,
            provider_mappings={
                ProviderMapping(item_id=item_id, provider_domain="test", provider_instance="test")
            },
        )

    async def test_add_and_play_next_preserve_owner_current_item_and_autoplay(self):
        self.library_guard = True
        await self.check_add_and_play_next(self.owner)

    async def test_unset_library_guard_credits_requester_on_existing_queue(self):
        await self.check_stock_additions()

    async def test_disabled_library_guard_credits_requester_on_existing_queue(self):
        self.library_guard = False
        await self.check_stock_additions()

    async def check_stock_additions(self):
        self.owner.provider_filter = ["different-provider"]
        self.viewer.provider_filter = ["test"]
        await self.check_add_and_play_next(self.viewer)
        self.ctrl.mass.webserver.auth.get_user.assert_not_awaited()

    async def check_add_and_play_next(self, expected_user):
        from music_assistant_models.enums import PlaybackState, QueueOption

        current = self.data.items[0]
        for option in (QueueOption.ADD, QueueOption.NEXT):
            track = self.track(option.value)
            await self.ctrl.play_media("q1", track, option)
            self.ctrl.mass.music.check_item_playable_for_user.assert_any_call(track, self.viewer)
            self.assertEqual(self.data.userid, self.owner.user_id)
            self.assertEqual(self.data.items[1].media_item.item_id, track.item_id)
            self.assertEqual(self.data.items[1].userid, expected_user.user_id)
            self.assertIs(self.data.queue.current_item, current)
            self.assertIn(current, self.data.items)
            self.assertEqual(self.data.queue.state, PlaybackState.PAUSED)
            self.assertFalse(self.data.autoplay_override)
            self.assertEqual(
                self.ctrl._media_resolver._resolve_media_items.call_args.kwargs["userid"],
                expected_user.user_id,
            )
        self.ctrl.play_index.assert_not_awaited()

    async def test_restricted_addition_is_rejected_without_queue_or_history_change(self):
        from music_assistant_models.enums import QueueOption
        from music_assistant_models.errors import InsufficientPermissions

        self.library_guard = True
        self.owner.provider_filter = ["different-provider"]
        before = self.data.to_cache()
        with self.assertRaises(InsufficientPermissions):
            await self.ctrl.play_media("q1", self.track("restricted"), QueueOption.ADD)
        self.assertEqual(self.data.to_cache(), before)
        self.ctrl.mass.music.mark_item_played.assert_not_called()

    async def test_private_audiobook_pin_is_rejected_before_shared_library_hydration(self):
        from music_assistant_models.enums import QueueOption
        from music_assistant_models.errors import InsufficientPermissions
        from music_assistant_models.media_items import Audiobook, ProviderMapping

        self.library_guard = True
        self.owner.provider_filter = ["shared"]
        book = Audiobook(
            item_id="1", provider="library", name="Book", duration=600,
            provider_mappings={
                ProviderMapping(item_id="42", provider_domain="abs", provider_instance=account)
                for account in ("shared", "private")
            },
        )
        self.ctrl._resolve_play_media_entry = AsyncMock(return_value=book)
        self.ctrl._played_copy = AsyncMock(return_value=("private", "42"))
        before = self.data.to_cache()
        with self.assertRaisesRegex(InsufficientPermissions, "audiobook copy"):
            await self.ctrl.play_media("q1", book, QueueOption.ADD)
        self.ctrl._media_resolver._resolve_media_items.assert_not_awaited()
        self.assertEqual(self.data.to_cache(), before)

    async def test_failed_replace_preserves_existing_queue_and_profile(self):
        from music_assistant_models.enums import QueueOption
        from music_assistant_models.errors import MediaNotFoundError

        self.ctrl._media_resolver._resolve_media_items.return_value = []
        self.ctrl._media_resolver._resolve_media_items.side_effect = None
        before = self.data.to_cache()
        with self.assertRaises(MediaNotFoundError):
            await self.ctrl.play_media("q1", self.track("missing"), QueueOption.REPLACE)
        self.assertEqual(self.data.to_cache(), before)

    async def test_player_rejection_restores_in_memory_profile_and_items(self):
        from music_assistant_models.enums import QueueOption

        before = self.data.to_cache()
        items = list(self.data.items)
        self.ctrl.play_index.side_effect = RuntimeError("fixture player rejection")
        with self.assertRaises(RuntimeError):
            await self.ctrl.play_media("q1", self.track("new"), QueueOption.REPLACE)
        self.assertEqual(self.data.to_cache(), before)
        self.assertEqual(self.data.items, items)

    async def test_successful_replace_establishes_the_requesting_profile(self):
        from music_assistant_models.enums import QueueOption

        await self.ctrl.play_media("q1", self.track("new"), QueueOption.REPLACE)
        self.assertEqual(self.data.userid, self.viewer.user_id)
        self.ctrl.play_index.assert_awaited_once()

    async def test_empty_queue_does_not_inherit_previous_profile(self):
        from music_assistant_models.enums import QueueOption
        from music_assistant.controllers.player_queues.state import PlayerQueueData

        self.data.items = []
        self.data.queue.items = 0
        self.data.queue.current_item = None
        self.data.queue.current_index = None
        await self.ctrl.play_media("q1", self.track("first"), QueueOption.ADD)
        self.assertEqual(self.data.userid, self.viewer.user_id)
        restored = PlayerQueueData.from_cache(self.data.to_cache(), self.data.items_to_cache())
        self.assertEqual(restored.userid, self.viewer.user_id)
        self.assertTrue(restored.playback_profile_known)

    async def test_display_permission_and_broadcast_privacy(self):
        from music_assistant_models.auth import User

        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "private", "display_name": None},
        )
        self.set_user(User(user_id="admin", username="admin", role="admin"))
        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "named", "display_name": "A"},
        )
        wire = self.data.queue.to_dict()
        self.assertNotIn("userid", wire)
        self.assertNotIn("playback_profile_known", wire)
        self.owner.display_name = "account@example.invalid"
        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "unknown", "display_name": None},
        )

    async def test_megan_display_name_round_trips_through_registered_command_contract(self):
        import json

        from music_assistant.helpers.api import APICommandHandler, parse_arguments
        from music_assistant.helpers.json import json_dumps
        from music_assistant_models.auth import Scope

        self.owner.display_name = "Megan"
        self.owner.username = "different-login-fixture"
        self.set_user(self.owner)
        target = self.ctrl.get_playback_profile
        self.assertEqual(target.api_cmd, "player_queues/playback_profile")
        self.assertEqual(target.api_required_scope, Scope.QUEUES_READ)
        handler = APICommandHandler.parse(
            target.api_cmd, target, required_scope=target.api_required_scope
        )
        arguments = parse_arguments(handler.signature, handler.type_hints, {"queue_id": "q1"})
        before = self.data.to_cache()
        wire = json.loads(json_dumps(await handler.target(**arguments)))
        self.assertEqual(wire, {"status": "named", "display_name": "Megan"})
        self.assertEqual(self.data.to_cache(), before)
        self.assertNotIn(self.owner.user_id, json_dumps(wire))
        self.assertNotIn(self.owner.username, json_dumps(wire))

    async def test_successful_unknown_read_does_not_infer_owner_from_requester(self):
        self.owner.display_name = "Megan"
        self.set_user(self.owner)
        self.data.userid = None
        self.data.playback_profile_known = False
        before = self.data.to_cache()
        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "unknown", "display_name": None},
        )
        self.assertEqual(self.data.to_cache(), before)
        self.ctrl.mass.webserver.auth.get_user.assert_not_awaited()

    async def test_missing_owner_and_valid_named_owner_are_distinct_from_lookup_exception(self):
        self.owner.display_name = "Megan"
        self.set_user(self.owner)
        self.ctrl.mass.webserver.auth.get_user.side_effect = None
        self.ctrl.mass.webserver.auth.get_user.return_value = None
        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "unknown", "display_name": None},
        )
        self.ctrl.mass.webserver.auth.get_user.return_value = self.owner
        self.assertEqual(
            await self.ctrl.get_playback_profile("q1"),
            {"status": "named", "display_name": "Megan"},
        )
        before = self.data.to_cache()
        self.ctrl.mass.webserver.auth.get_user.side_effect = RuntimeError("fixture read failure")
        with self.assertRaises(RuntimeError):
            await self.ctrl.get_playback_profile("q1")
        self.assertEqual(self.data.to_cache(), before)


if __name__ == "__main__":
    unittest.main()

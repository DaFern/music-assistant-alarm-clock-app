"""Exercise actual patched MA controller/decorator methods with fake I/O."""

import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
from types import SimpleNamespace as NS, MethodType
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from music_assistant.controllers.player_queues.chapter_control import ChapterControl
from music_assistant.controllers.player_queues.chapter_navigation import NavigationError
from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant.controllers.player_queues.state import PlayerQueueData
from music_assistant_models.enums import PlaybackState
from music_assistant_models.errors import InsufficientPermissions
from music_assistant_models.media_items import Audiobook, MediaItemMetadata, MediaItemChapter
from music_assistant_models.player_queue import PlayerQueue
from music_assistant_models.queue_item import QueueItem

ROOT = Path(__file__).resolve().parent
FIXTURE = json.loads((ROOT / "fixtures/chamber.json").read_text())


class ReentrantLock:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.owner = None
        self.depth = 0

    @asynccontextmanager
    async def enter(self):
        task = asyncio.current_task()
        if self.owner is not task:
            await self.lock.acquire()
            self.owner = task
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1
            if self.depth == 0:
                self.owner = None
                self.lock.release()


class Harness:
    """Real MA wire/server model objects; devices/provider/network are fake."""

    def __init__(self):
        self.wall = 2000.0
        self.clock = 500.0
        self.book = Audiobook(item_id="3", provider="library", name="Chamber",
                              provider_mappings=set(), duration=34623,
                              metadata=MediaItemMetadata(chapters=[
                                  MediaItemChapter(**row) for row in FIXTURE["chapters"]]))
        item = QueueItem("queue", "item", "Chamber", 34623, media_item=self.book)
        queue = PlayerQueue("queue", True, "Speaker", True, 1,
                            current_index=0, current_item=item,
                            state=PlaybackState.PLAYING,
                            elapsed_time=14210, elapsed_time_last_updated=time.time())
        self.data = PlayerQueueData(queue=queue, userid="charlotte", session_id="session-1")
        self._queue_data = {"queue": self.data}
        self.player = NS(offline_by_power_control=False, extra_data={}, state=NS(
            active_source="queue", playback_state=PlaybackState.PLAYING))
        self.lock = ReentrantLock()
        self.mass = NS(players=NS(
            get_group_and_player_lock=lambda queue_id: self.lock.enter(),
            get_player=lambda *args: self.player),
            music=NS(get_item_by_uri=AsyncMock(return_value=self.book)))
        self._check_player_permission = Mock()
        self._drop_pending_step = Mock()
        self._show_play_action = MethodType(PlayerQueuesController._show_play_action, self)
        self._require_active_queue = lambda queue_id: self._queue_data[queue_id].queue
        self._get_file_seek_protocol = Mock(return_value=None)
        self.get_active_queue = lambda player_id: self.data.queue if self.player.state.active_source == "queue" else None
        self.get = lambda queue_id: self._queue_data.get(queue_id).queue if queue_id in self._queue_data else None
        self.signal_update = Mock()
        self.on_player_update = Mock()
        self._play_index = AsyncMock()
        self._chapters = ChapterControl(self, clock=lambda: self.clock, wall=lambda: self.wall)
        self._seek_unlocked = MethodType(PlayerQueuesController._seek_unlocked, self)
        self._chapter_commit_locked = MethodType(PlayerQueuesController._chapter_commit_locked, self)
        self.seek = MethodType(PlayerQueuesController.seek, self)
        self._chapter_owner = lambda: "ma-principal"
        self.chapter_prepare = MethodType(PlayerQueuesController.chapter_prepare, self)
        self.chapter_compare_and_seek = MethodType(PlayerQueuesController.chapter_compare_and_seek, self)

    async def prepare(self, request="request-1", action="number", chapter=9, owner="ma-principal"):
        return await self._chapters.prepare(
            owner, "paired-player", request, self.wall, action, chapter)

    async def commit(self, prepared, request="request-1", owner="ma-principal"):
        return await self._chapter_commit_locked("queue", owner, prepared["ticket"], request)


class ServerCASTests(unittest.IsolatedAsyncioTestCase):
    async def test_endpoint_metadata_uses_existing_authenticated_control_scope(self):
        from music_assistant.helpers.api import APICommandHandler, parse_arguments
        from music_assistant_models.auth import Scope
        host = Harness()
        for method in (host.chapter_prepare, host.chapter_compare_and_seek):
            parsed = APICommandHandler.parse(
                method.api_cmd, method, authenticated=method.api_authenticated,
                required_scope=method.api_required_scope)
            self.assertTrue(parsed.authenticated)
            self.assertEqual(parsed.required_scope, Scope.QUEUES_CONTROL)
        method = host.chapter_compare_and_seek
        parsed = APICommandHandler.parse(method.api_cmd, method)
        with self.assertRaises(Exception):
            parse_arguments(parsed.signature, parsed.type_hints,
                            {"ticket": "t", "request_id": "r", "position": 9000},
                            strict=True)

    async def test_missing_authenticated_principal_refused(self):
        from music_assistant_models.errors import InvalidCommand
        import music_assistant.controllers.player_queues.controller as module
        host = Harness()
        host._chapter_owner = MethodType(PlayerQueuesController._chapter_owner, host)
        with patch.object(module, "get_current_user", return_value=None):
            with self.assertRaises(InvalidCommand):
                await host.chapter_prepare("paired-player", "r", host.wall, "number", 9)
        host._play_index.assert_not_awaited()

    async def test_real_controller_seeks_at_actual_nine_not_credit_index(self):
        host = Harness()
        selected = await host.prepare()
        result = await host.commit(selected)
        self.assertEqual(result, {"status": "applied", "chapter_number": 9, "position": 13733})
        host._play_index.assert_awaited_once_with("queue", 0, 13733, fade_in=False,
                                                allow_skip_on_error=False)
        self.assertEqual(host.data.userid, "charlotte")
        self.assertEqual(host.data.queue.current_item.media_item.uri, "library://audiobook/3")

    async def test_changed_book_while_waiting_for_real_decorator_lock_has_no_seek(self):
        host = Harness()
        prepared = await host.prepare()
        before = host.data.queue.elapsed_time
        async with host.lock.enter():
            pending = asyncio.create_task(host.commit(prepared))
            await asyncio.sleep(0)  # commit is now waiting for the playback lock
            host.data.queue.current_item = QueueItem(
                "queue", "different-item", "Other book", 40000,
                media_item=Audiobook(item_id="2", provider="library", name="Other",
                                    provider_mappings=set(), duration=40000))
        with self.assertRaises(NavigationError):
            await pending
        self.assertEqual(host.data.queue.elapsed_time, before)
        host._play_index.assert_not_awaited()

    async def test_same_book_restarted_session_while_waiting_is_rejected(self):
        host = Harness()
        prepared = await host.prepare()
        async with host.lock.enter():
            pending = asyncio.create_task(host.commit(prepared))
            await asyncio.sleep(0)
            host.data.session_id = "session-2"  # URI AND item ID remain identical
        with self.assertRaises(NavigationError):
            await pending
        host._play_index.assert_not_awaited()
        self.assertEqual(host.data.queue.elapsed_time, 14210)

    async def test_changed_account_source_or_queue_record_is_rejected(self):
        for change in ("account", "source", "record", "item", "paused"):
            host = Harness()
            prepared = await host.prepare()
            if change == "account":
                host.data.userid = "daniel"
            elif change == "source":
                host.player.state.active_source = "external"
            elif change == "record":
                host.data = PlayerQueueData(queue=host.data.queue, userid="charlotte",
                                           session_id="session-1")
                host._queue_data["queue"] = host.data
            elif change == "item":
                host.data.queue.current_item.queue_item_id = "new-item-same-book"
            else:
                host.data.queue.state = PlaybackState.PAUSED
            with self.subTest(change=change), self.assertRaises(NavigationError):
                await host.commit(prepared)
            host._play_index.assert_not_awaited()

    async def test_book_changes_during_async_metadata_read_is_rejected(self):
        host = Harness()
        async def changed(uri):
            host.data.session_id = "new-session"
            return host.book
        host.mass.music.get_item_by_uri.side_effect = changed
        with self.assertRaises(NavigationError):
            await host.prepare()
        host._play_index.assert_not_awaited()

    async def test_final_mutation_guard_not_just_precheck(self):
        host = Harness()
        prepared = await host.prepare()
        original = host._seek_unlocked
        async def race(queue_id, position, **kwargs):
            host.data.session_id = "changed-immediately-before-mutation"
            await original(queue_id, position, **kwargs)
        host._seek_unlocked = race
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        host._play_index.assert_not_awaited()
        self.assertEqual(host.data.queue.elapsed_time, 14210)

    async def test_expiry_at_mutation_is_rejected(self):
        host = Harness()
        prepared = await host.prepare()
        original = host._seek_unlocked
        async def expired(queue_id, position, **kwargs):
            host.clock += 21
            await original(queue_id, position, **kwargs)
        host._seek_unlocked = expired
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        host._play_index.assert_not_awaited()

    async def test_two_concurrent_commits_produce_one_seek(self):
        host = Harness()
        prepared = await host.prepare()
        results = await asyncio.gather(host.commit(prepared), host.commit(prepared))
        self.assertEqual({r["status"] for r in results}, {"applied", "duplicate"})
        host._play_index.assert_awaited_once()

    async def test_duplicate_prepare_after_lock_wait_reserves_only_one_ticket(self):
        host = Harness()
        async with host.lock.enter():
            first = asyncio.create_task(host.prepare())
            second = asyncio.create_task(host.prepare())
            await asyncio.sleep(0)
        outcomes = await asyncio.gather(first, second, return_exceptions=True)
        self.assertEqual(len(host._chapters.tickets), 1)
        self.assertEqual(len(host._chapters.requests), 1)
        self.assertTrue(any(isinstance(x, dict) for x in outcomes))
        host._play_index.assert_not_awaited()

    async def test_waiting_for_lock_does_not_bypass_capacity_bound(self):
        host = Harness()
        host._chapters.MAX_RECORDS = 1
        async with host.lock.enter():
            first = asyncio.create_task(host.prepare())
            second = asyncio.create_task(host.prepare("request-2"))
            await asyncio.sleep(0)
        outcomes = await asyncio.gather(first, second, return_exceptions=True)
        self.assertEqual(len(host._chapters.tickets), 1)
        self.assertEqual(sum(isinstance(x, NavigationError) for x in outcomes), 1)

    async def test_concurrent_different_chapter_tickets_second_becomes_stale(self):
        host = Harness()
        one = await host.prepare()
        two = await host.prepare("request-2", "number", 10)
        await host.commit(one)
        with self.assertRaises(NavigationError):
            await host.commit(two, "request-2")
        host._play_index.assert_awaited_once()

    async def test_duplicate_prepare_reuses_ticket_not_recomputed_relative_skip(self):
        host = Harness()
        prepared = await host.prepare(action="next", chapter=None)
        self.assertEqual(await host.prepare(action="next", chapter=None), prepared)
        await host.commit(prepared)
        self.assertEqual(await host.prepare(action="next", chapter=None), prepared)
        result = await host.commit(prepared)
        self.assertEqual(result["status"], "duplicate")
        host._play_index.assert_awaited_once()

    async def test_same_request_cannot_be_changed_to_another_command(self):
        host = Harness()
        await host.prepare()
        with self.assertRaises(NavigationError):
            await host.prepare(chapter=10)
        host._play_index.assert_not_awaited()

    async def test_cross_principal_or_request_cannot_claim_ticket(self):
        host = Harness()
        prepared = await host.prepare()
        for owner, req in (("other-principal", "request-1"), ("ma-principal", "different-request")):
            with self.subTest(owner=owner), self.assertRaises(NavigationError):
                await host.commit(prepared, request=req, owner=owner)
        host._play_index.assert_not_awaited()

    async def test_uncertain_error_is_not_retryable(self):
        host = Harness()
        prepared = await host.prepare()
        host._play_index.side_effect = TimeoutError("uncertain")
        with self.assertRaises(TimeoutError):
            await host.commit(prepared)
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        host._play_index.assert_awaited_once()

    async def test_expired_ticket_cannot_prepare_fresh_with_same_request(self):
        host = Harness()
        prepared = await host.prepare()
        host.clock += 21
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        with self.assertRaises(NavigationError):
            await host.prepare()

    async def test_old_or_pre_restart_request_rejected(self):
        host = Harness()
        for timestamp in (1999, 1000, 2006, float("nan"), True):
            with self.subTest(timestamp=timestamp), self.assertRaises(NavigationError):
                await host._chapters.prepare("ma-principal", "paired-player", "r", timestamp, "number", 9)

    async def test_bounded_ledger_denies_instead_of_evicting_active_dedup(self):
        host = Harness()
        host._chapters.MAX_RECORDS = 1
        await host.prepare()
        with self.assertRaises(NavigationError):
            await host.prepare("request-2")
        self.assertEqual(len(host._chapters.tickets), 1)

    async def test_retention_prunes_but_request_age_still_blocks_replay(self):
        host = Harness()
        await host.prepare()
        host.clock += 601
        host.wall += 601
        host._chapters._prune()
        self.assertFalse(host._chapters.tickets)
        with self.assertRaises(NavigationError):
            await host._chapters.prepare("ma-principal", "paired-player", "request-1", 2000, "number", 9)

    async def test_permission_revocation_before_commit_is_rechecked(self):
        host = Harness()
        prepared = await host.prepare()
        host._check_player_permission.side_effect = InsufficientPermissions("denied")
        with self.assertRaises(InsufficientPermissions):
            await host.commit(prepared)
        host._play_index.assert_not_awaited()

    async def test_missing_owner_or_system_queue_refused(self):
        host = Harness()
        host.data.userid = None
        with self.assertRaises(NavigationError):
            await host.prepare()
        host._play_index.assert_not_awaited()

    async def test_normal_seek_still_has_original_fallback(self):
        host = Harness()
        await host.seek("queue", 100)
        host._play_index.assert_awaited_once_with("queue", 0, 100, fade_in=False)

    async def test_ordinary_seek_invalidates_previous_chapter_request(self):
        host = Harness()
        prepared = await host.prepare()
        await host.seek("queue", 100)
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        self.assertEqual(host._play_index.await_count, 1)

    async def test_pause_blocks_commit_and_invalidates_ticket_before_player_feedback(self):
        host = Harness()
        prepared = await host.prepare()
        entered, release = asyncio.Event(), asyncio.Event()

        async def pause_player(queue_id):
            entered.set()
            await release.wait()

        host._resolve_queue_id = lambda queue_id: queue_id
        host.mass.cancel_timer = Mock()
        host.mass.streams = Mock()
        host.mass.players._cancel_member_power_ons = Mock()
        host.mass.players._handle_cmd_pause = pause_player
        host._set_transitioning = host._start_pause_watch = Mock()
        host._capture_alarm_external_command = host._confirm_alarm_external_command = Mock()
        host._end_stream_slot_reservations = Mock()
        host._item_position = Mock(return_value=14210)
        pause = asyncio.create_task(PlayerQueuesController.pause(host, "queue"))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            pending = asyncio.create_task(host.commit(prepared))
            await asyncio.sleep(0)
            self.assertFalse(pending.done())
        finally:
            release.set()
            await pause
        with self.assertRaises(NavigationError):
            await pending
        host._play_index.assert_not_awaited()

    async def test_observed_pause_then_play_same_stream_invalidates_ABA(self):
        host = Harness()
        prepared = await host.prepare()
        host.player.state.playback_state = PlaybackState.PAUSED
        host._chapters.observe("queue")
        host.player.state.playback_state = PlaybackState.PLAYING
        host._chapters.observe("queue")
        with self.assertRaises(NavigationError):
            await host.commit(prepared)
        host._play_index.assert_not_awaited()

    async def test_normal_elapsed_updates_do_not_make_ticket_stale(self):
        host = Harness()
        prepared = await host.prepare()
        host.data.queue.elapsed_time += 3
        host.data.queue.elapsed_time_last_updated = time.time()
        host._chapters.observe("queue")
        self.assertEqual((await host.commit(prepared))["status"], "applied")

    async def test_no_chapter_next_book_on_missing_final_chapter(self):
        host = Harness()
        host.data.queue.elapsed_time = 16000
        with self.assertRaises(NavigationError):
            await host.prepare(action="next", chapter=None)
        host._play_index.assert_not_awaited()

    async def test_chapter_provider_error_does_not_skip_to_another_book(self):
        # Run the actual _play_index method through its first provider failure,
        # not a stand-in implementation of error fallback.
        from music_assistant_models.errors import MediaNotFoundError
        host = Harness()
        host.mass.cancel_timer = Mock()
        host.mass.streams = NS(
            audio=NS(briefings=NS(cancel_queue=Mock())),
            audio_processing=NS(start_session=Mock()))
        host.data.queue.current_item.extra_attributes["playback_speed"] = 1.0
        host._set_transitioning = Mock()
        host._own_play_action = MethodType(PlayerQueuesController._own_play_action, host)
        host._reset_load_state = Mock()
        host._open_session = Mock(return_value="new-session")
        host._load_start_item = MethodType(PlayerQueuesController._load_start_item, host)
        host.logger = Mock()
        host.get_item = lambda queue_id, index: host.data.queue.current_item
        host._load_item = AsyncMock(side_effect=MediaNotFoundError("missing"))
        host._get_next_index = Mock(return_value=1)
        host._end_failed_start = AsyncMock()
        with self.assertRaises(MediaNotFoundError):
            await PlayerQueuesController._play_index(
                host, "queue", 0, 13733, False, allow_skip_on_error=False)
        host._load_item.assert_awaited_once()
        host._get_next_index.assert_not_called()

"""Sparse UI audiobook objects must retain chapters in the real queue wire format."""

import asyncio
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock

from music_assistant.controllers.player_queues.helpers import build_queue_item
from music_assistant.controllers.player_queues.media_resolver import MediaResolver
from music_assistant_models.errors import InvalidDataError, MediaNotFoundError
from music_assistant_models.media_items import (
    Audiobook, MediaItemChapter, MediaItemMetadata, Track,
)
from music_assistant_models.queue_item import QueueItem

FIXTURE = json.loads((Path(__file__).parent / "fixtures/chamber.json").read_text())


def book(*, chapters=None, item_id="3", provider="library", resume=1234):
    return Audiobook(
        item_id=item_id, provider=provider, name="Chamber", provider_mappings=set(),
        duration=FIXTURE["duration"], resume_position_ms=resume, fully_played=False,
        metadata=MediaItemMetadata(description="Keep UI metadata", chapters=chapters),
    )


def full_book(**kwargs):
    return book(chapters=[MediaItemChapter(**row) for row in FIXTURE["chapters"]], **kwargs)


class AudiobookQueueMetadataTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.full = full_book(resume=999999)
        self.full.fully_played = True
        self.music = NS(
            get_item_by_uri=AsyncMock(return_value=self.full),
            get_resume_position=AsyncMock(return_value=(False, 14210000)),
        )
        self.host = NS(mass=NS(music=self.music), logger=Mock())
        self.resolver = MediaResolver(self.host)

    async def resolve(self, item, *, start_item=None, userid="charlotte"):
        return await self.resolver._resolve_media_items(
            item, start_item, userid=userid, queue_id="office",
        )

    async def test_sparse_ui_book_gets_chapters_before_building_queue_item(self):
        partial = book()
        resolved, = await self.resolve(partial)
        queued = build_queue_item("office", resolved)
        wire = queued.to_dict()["media_item"]
        self.assertEqual(wire["metadata"]["chapters"], self.full.to_dict()["metadata"]["chapters"])
        self.assertEqual(wire["uri"], partial.uri)
        self.music.get_item_by_uri.assert_awaited_once_with(
            partial.uri, allow_update_metadata=False,
        )

    async def test_empty_chapter_list_is_hydrated_too(self):
        resolved, = await self.resolve(book(chapters=[]))
        self.assertEqual(len(resolved.metadata.chapters), len(FIXTURE["chapters"]))

    async def test_keeps_explicit_account_resume_not_fetched_objects_progress(self):
        partial = book()
        resolved, = await self.resolve(partial)
        self.assertEqual(resolved.resume_position_ms, 14210000)
        self.music.get_resume_position.assert_awaited_once_with(
            resolved, userid="charlotte",
        )
        self.assertEqual(self.full.resume_position_ms, 999999)
        self.assertTrue(self.full.fully_played)
        self.assertFalse(resolved.fully_played)
        self.assertEqual(partial.resume_position_ms, 1234)
        self.assertIsNone(partial.metadata.chapters)
        self.assertEqual(resolved.metadata.description, "Keep UI metadata")

    async def test_chapters_are_detached_from_fetched_and_input_metadata(self):
        partial = book()
        resolved, = await self.resolve(partial)
        self.assertIsNot(resolved.metadata, partial.metadata)
        self.assertIsNot(resolved.metadata.chapters, self.full.metadata.chapters)
        self.assertIsNot(resolved.metadata.chapters[0], self.full.metadata.chapters[0])
        resolved.metadata.chapters.pop(0)
        self.assertEqual(self.full.metadata.chapters[0].name, "Opening Credits")
        self.assertEqual(len(self.full.metadata.chapters), len(FIXTURE["chapters"]))

    async def test_cache_roundtrip_keeps_chapter_buttons_data(self):
        resolved, = await self.resolve(book())
        queued = build_queue_item("office", resolved)
        restored = QueueItem.from_cache(deepcopy(queued.to_cache()))
        self.assertEqual(len(restored.media_item.metadata.chapters), len(FIXTURE["chapters"]))
        self.assertEqual(
            restored.to_dict()["media_item"]["metadata"]["chapters"],
            queued.to_dict()["media_item"]["metadata"]["chapters"],
        )
        self.assertIsInstance(restored.media_item, Audiobook)

    async def test_complete_audiobook_needs_no_extra_lookup(self):
        complete = full_book()
        resolved, = await self.resolve(complete)
        self.assertIs(resolved, complete)
        self.music.get_item_by_uri.assert_not_awaited()
        self.assertEqual(resolved.resume_position_ms, 14210000)

    async def test_ui_chapter_selection_uses_metadata_position_not_story_number(self):
        resolved, = await self.resolve(book(), start_item="10")
        self.assertEqual(resolved.resume_position_ms, 13732514)
        self.music.get_resume_position.assert_not_awaited()

    async def test_book_without_chapters_still_plays_with_normal_resume(self):
        self.music.get_item_by_uri.return_value = book()
        partial = book()
        resolved, = await self.resolve(partial)
        self.assertIs(resolved, partial)
        self.assertIsNone(resolved.metadata.chapters)
        self.assertEqual(resolved.resume_position_ms, 14210000)

    async def test_unavailable_metadata_does_not_break_ordinary_book_playback(self):
        for error in (MediaNotFoundError("private provider detail"), TimeoutError("private detail")):
            with self.subTest(error=type(error).__name__):
                self.music.get_item_by_uri.side_effect = error
                self.resolver.logger.reset_mock()
                partial = book()
                resolved, = await self.resolve(partial)
                self.assertIs(resolved, partial)
                self.assertEqual(resolved.resume_position_ms, 14210000)
                self.resolver.logger.warning.assert_called_once()
                self.assertNotIn("private", str(self.resolver.logger.warning.call_args))
                self.assertNotIn(str(error), str(self.resolver.logger.warning.call_args))

    async def test_different_book_cannot_supply_chapters_or_replace_requested_book(self):
        self.music.get_item_by_uri.return_value = full_book(item_id="other")
        partial = book()
        resolved, = await self.resolve(partial)
        self.assertIs(resolved, partial)
        self.assertIsNone(resolved.metadata.chapters)
        self.assertEqual(resolved.uri, "library://audiobook/3")
        self.resolver.logger.warning.assert_called_once()

    async def test_provider_alias_is_not_silently_treated_as_same_book(self):
        partial = book(provider="audiobookshelf--test")
        resolved, = await self.resolve(partial)
        self.assertIs(resolved, partial)
        self.assertIsNone(resolved.metadata.chapters)
        self.assertEqual(resolved.provider, "audiobookshelf--test")

    async def test_wrong_media_type_is_not_substituted(self):
        self.music.get_item_by_uri.return_value = Track(
            item_id="3", provider="library", name="Music", provider_mappings=set(),
        )
        partial = book()
        resolved, = await self.resolve(partial)
        self.assertIs(resolved, partial)
        self.assertIsNone(resolved.metadata.chapters)

    async def test_explicit_missing_chapter_still_fails_instead_of_starting_wrong_part(self):
        self.music.get_item_by_uri.return_value = book()
        with self.assertRaises(InvalidDataError):
            await self.resolve(book(), start_item="10")
        self.music.get_resume_position.assert_not_awaited()

    async def test_cancelled_request_is_not_swallowed_or_resumed(self):
        self.music.get_item_by_uri.side_effect = asyncio.CancelledError
        with self.assertRaises(asyncio.CancelledError):
            await self.resolve(book())
        self.music.get_resume_position.assert_not_awaited()

    async def test_unexpected_programming_error_is_not_hidden(self):
        self.music.get_item_by_uri.side_effect = RuntimeError("bug")
        with self.assertRaisesRegex(RuntimeError, "bug"):
            await self.resolve(book())
        self.music.get_resume_position.assert_not_awaited()

    async def test_normal_track_path_is_unchanged(self):
        track = Track(item_id="t", provider="library", name="Song", provider_mappings=set())
        resolved, = await self.resolve(track)
        self.assertIs(resolved, track)
        self.music.get_item_by_uri.assert_not_awaited()
        self.music.get_resume_position.assert_not_awaited()


if __name__ == "__main__":
    unittest.main(verbosity=2)

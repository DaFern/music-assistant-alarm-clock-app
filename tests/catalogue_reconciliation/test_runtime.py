"""Offline regressions using the actual installed MusicProvider and ABS methods."""

from types import SimpleNamespace as N
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from music_assistant_models.enums import MediaType, ProviderType
from music_assistant_models.errors import InvalidDataError

from music_assistant.constants import CONF_ENTRY_LIBRARY_SYNC_DELETIONS, CONF_LOG_LEVEL
from music_assistant.models.music_provider import MusicProvider
from music_assistant.providers import audiobookshelf as abs_provider
from music_assistant.providers.plex import PlexProvider

INSTANCE = "offline-account"
LISTED = {"album-one": 1, "album-two": 2}
ROWS = [
    {"item_id": 1, "provider_item_id": "album-one"},
    {"item_id": 1, "provider_item_id": "replaced"},
    {"item_id": 2, "provider_item_id": "album-two"},
    {"item_id": 3, "provider_item_id": "revoked"},
]


class FixtureProvider(MusicProvider):
    """Exercise real sync code against mocked catalogue/cache/database/dispatch."""

    listed = LISTED
    skipped = None
    incomplete = False
    streaming = False
    authoritative = True
    abort_listing = False

    @property
    def is_streaming_provider(self):
        return self.streaming

    def has_authoritative_library_snapshot(self, media_type):
        return self.authoritative and media_type == MediaType.ALBUM

    async def get_library_albums(self):
        if self.incomplete:
            self.report_skipped_sync_item(MediaType.ALBUM, None, InvalidDataError("no id"))
        for item_id in self.listed:
            album = MagicMock()
            album.item_id = item_id
            album.name = "Offline album"
            album.favorite = False
            album.metadata.genres = None
            album.metadata.images = []
            album.provider_mappings = [MagicMock()]
            yield album
        if self.skipped:
            self.report_skipped_sync_item(
                MediaType.ALBUM, self.skipped, InvalidDataError("offline parse failure")
            )
        if self.abort_listing:
            raise RuntimeError("Incomplete offline pagination")


def fixture(*, listed=None, rows=None, deletions=True):
    listed = LISTED if listed is None else listed
    rows = ROWS if rows is None else rows
    mass = MagicMock()
    mass.cache.get = AsyncMock(return_value=None)
    mass.cache.set = AsyncMock()
    mass.music.library_supported.return_value = True
    mass.music.genres.sync_media_item_genres = AsyncMock()
    mass.music.favorites.record_from_provider = AsyncMock()
    mass.music.albums.get_library_item_sync_details = AsyncMock(return_value=None)
    mass.music.albums.add_item_to_library = AsyncMock(
        side_effect=lambda item: N(item_id=listed[item.item_id], favorite=False, metadata=N(images=[]))
    )
    mass.music.get_controller.return_value = AsyncMock()

    async def iter_items(_table, match):
        # A shared database may contain another account's rows. Only the
        # queried account's mappings can enter the deletion pass.
        assert match == {"media_type": "album", "provider_instance": INSTANCE}
        for row in rows:
            if row.get("provider_instance", INSTANCE) == INSTANCE:
                yield row

    mass.music.database.iter_items = iter_items
    manifest = MagicMock(type=ProviderType.MUSIC, domain="test")
    config = MagicMock(instance_id=INSTANCE, domain="test")
    values = {CONF_LOG_LEVEL: "GLOBAL", CONF_ENTRY_LIBRARY_SYNC_DELETIONS.key: deletions}
    config.get_value.side_effect = lambda key, default=None: values.get(key, default)
    provider = FixtureProvider(mass, manifest, config)
    provider.listed = listed
    return provider, mass


def removed(mass):
    return {
        call.args
        for call in mass.music.get_controller.return_value.remove_provider_mapping.await_args_list
    }


class CatalogueTests(unittest.IsolatedAsyncioTestCase):
    async def test_revoked_and_replaced_mappings_removed_without_previous_cache(self):
        provider, mass = fixture()
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(
            [call.args for call in mass.music.favorites.record_from_provider.await_args_list],
            [(INSTANCE, MediaType.ALBUM, item_id, False) for item_id in LISTED.values()],
        )
        self.assertEqual(removed(mass), {(1, INSTANCE, "replaced"), (3, INSTANCE, "revoked")})
        controller = mass.music.get_controller.return_value
        controller.remove_item_from_library.assert_not_awaited()
        controller.set_provider_mappings.assert_not_awaited()

    async def test_shared_item_other_account_mapping_is_not_removed(self):
        rows = [
            *ROWS,
            {"item_id": 3, "provider_item_id": "other", "provider_instance": "other-account"},
        ]
        provider, mass = fixture(rows=rows)
        await provider.sync_library(MediaType.ALBUM)
        self.assertTrue(removed(mass))
        self.assertTrue(all(args[1] == INSTANCE for args in removed(mass)))

    async def test_previous_cache_does_not_trigger_whole_item_deletion(self):
        provider, mass = fixture()
        mass.cache.get.return_value = [1, 2, 3]
        await provider.sync_library(MediaType.ALBUM)
        self.assertIn((3, INSTANCE, "revoked"), removed(mass))
        mass.music.get_controller.return_value.remove_item_from_library.assert_not_awaited()

    async def test_known_skipped_item_is_not_revoked(self):
        provider, mass = fixture()
        provider.skipped = "revoked"
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), {(1, INSTANCE, "replaced")})

    async def test_unknown_skip_blocks_all_removals(self):
        provider, mass = fixture()
        provider.incomplete = True
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), set())

    async def test_pagination_exception_blocks_all_removals(self):
        provider, mass = fixture()
        provider.abort_listing = True
        with self.assertRaisesRegex(RuntimeError, "Incomplete offline pagination"):
            await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), set())

    async def test_deletions_disabled_retains_all_mappings(self):
        provider, mass = fixture(deletions=False)
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), set())

    async def test_streaming_catalogue_retains_unlisted_mappings(self):
        provider, mass = fixture()
        provider.streaming = True
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), set())

    async def test_non_authoritative_source_does_not_prune_unlisted_items(self):
        provider, mass = fixture()
        provider.authoritative = False
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), {(1, INSTANCE, "replaced")})

    async def test_complete_empty_snapshot_removes_only_this_accounts_mappings(self):
        provider, mass = fixture(listed={})
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(len(removed(mass)), len(ROWS))
        self.assertTrue(all(args[1] == INSTANCE for args in removed(mass)))

    async def test_mismatched_ids_fail_closed(self):
        provider, mass = fixture(listed={"different-one": 1, "different-two": 2})
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), set())

    async def test_numeric_source_ids_match_text_database_ids(self):
        rows = [
            {"item_id": 1, "provider_item_id": "101"},
            {"item_id": 1, "provider_item_id": "99"},
        ]
        provider, mass = fixture(listed={101: 1}, rows=rows)
        await provider.sync_library(MediaType.ALBUM)
        self.assertEqual(removed(mass), {(1, INSTANCE, "99")})

    def test_provider_opt_in_is_restricted_to_enumerated_media_types(self):
        for media_type in MediaType:
            self.assertFalse(MusicProvider.has_authoritative_library_snapshot(None, media_type))
            self.assertEqual(
                PlexProvider.has_authoritative_library_snapshot(None, media_type),
                media_type in (MediaType.ALBUM, MediaType.TRACK, MediaType.AUDIOBOOK),
            )
            self.assertEqual(
                abs_provider.Audiobookshelf.has_authoritative_library_snapshot(None, media_type),
                media_type == MediaType.AUDIOBOOK,
            )


def abs_fixture(*, expanded=None):
    async def pages(**_kwargs):
        yield N(results=[N(id_="present"), N(id_="missing"), N(id_="ebook")])
        yield N(results=[])

    if expanded is None:
        expanded = [
            N(id_="present", media=N(tracks=[object()])),
            N(id_="ebook", media=N(tracks=[])),
            N(id_="outside-page", media=N(tracks=[object()])),
        ]
    client = N(
        get_library_items=pages,
        get_library_item_batch_book=AsyncMock(return_value=expanded),
        token="offline-test",
    )
    return N(
        libraries=N(audiobooks={"library": N(item_ids=set())}),
        _client=client,
        _get_audiobook_narrators=AsyncMock(return_value=[]),
        instance_id=INSTANCE,
        domain="audiobookshelf",
        get_setup_value=lambda _key: "https://example.invalid",
        report_skipped_sync_item=MagicMock(),
    )


class AudiobookshelfTests(unittest.IsolatedAsyncioTestCase):
    async def test_browse_excludes_missing_ebook_and_unlisted_expansions(self):
        provider = abs_fixture()
        with patch.object(abs_provider, "parse_audiobook", return_value="parsed") as parser:
            result = [
                item async for item in abs_provider.Audiobookshelf.get_library_audiobooks(provider)
            ]
        self.assertEqual(result, ["parsed"])
        self.assertEqual(provider.libraries.audiobooks["library"].item_ids, {"present"})
        parser.assert_called_once()
        skipped = provider.report_skipped_sync_item.call_args_list
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0].args[:2], (MediaType.AUDIOBOOK, "missing"))

    async def test_missing_batch_details_are_reported_not_confirmed_revocations(self):
        provider = abs_fixture(expanded=[])
        result = [
            item async for item in abs_provider.Audiobookshelf.get_library_audiobooks(provider)
        ]
        self.assertEqual(result, [])
        self.assertEqual(provider.libraries.audiobooks["library"].item_ids, set())
        self.assertEqual(
            {call.args[1] for call in provider.report_skipped_sync_item.call_args_list},
            {"present", "missing", "ebook"},
        )

    async def test_batch_exception_propagates_without_populating_browse(self):
        provider = abs_fixture()
        provider._client.get_library_item_batch_book.side_effect = RuntimeError("offline batch")
        with self.assertRaisesRegex(RuntimeError, "offline batch"):
            _ = [
                item async for item in abs_provider.Audiobookshelf.get_library_audiobooks(provider)
            ]
        self.assertEqual(provider.libraries.audiobooks["library"].item_ids, set())


if __name__ == "__main__":
    unittest.main()

"""A Plex reauthorization failure must not become a permanently missing queue item."""

from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock, patch

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant.controllers.streams.audio import StreamsAudio
from music_assistant.controllers.streams.source_selection import SourceSelection
from music_assistant.providers.plex.constants import ERR_PROFILE_AUTH_FAILED
from music_assistant_models.enums import MediaType
from music_assistant_models.errors import (
    AudioError,
    LoginFailed,
    MediaNotFoundError,
    QueueEmpty,
    RateLimited,
    ResourceTemporarilyUnavailable,
)


def audio_fixture(errors):
    audio = SourceSelection(Mock(), Mock())
    audio.logger = Mock()
    providers = [NS(instance_id="test", get_stream_details=AsyncMock(side_effect=error)) for error in errors]
    candidates = [(NS(item_id=f"item-{i}", provider_instance="test"), provider) for i, provider in enumerate(providers)]
    return audio, candidates


class AuthClassificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_login_failure_keeps_its_actionable_message_and_cause(self):
        audio, candidates = audio_fixture([LoginFailed(ERR_PROFILE_AUTH_FAILED)])
        with self.assertRaises(ResourceTemporarilyUnavailable) as caught:
            await audio.request_streamdetails(candidates, NS(media_type=MediaType.TRACK))
        self.assertEqual(str(caught.exception), ERR_PROFILE_AUTH_FAILED)
        self.assertIsInstance(caught.exception.__cause__, LoginFailed)

    async def test_another_already_eligible_provider_can_still_succeed(self):
        audio, candidates = audio_fixture([LoginFailed(ERR_PROFILE_AUTH_FAILED), None])
        resolved = object()
        candidates[1][1].get_stream_details = AsyncMock(return_value=resolved)
        result = await audio.request_streamdetails(candidates, NS(media_type=MediaType.TRACK))
        self.assertIs(result, resolved)
        for mapping, provider in candidates:
            provider.get_stream_details.assert_awaited_once_with(mapping.item_id, MediaType.TRACK)

    async def test_no_candidates_and_genuinely_missing_tracks_keep_existing_semantics(self):
        audio, candidates = audio_fixture([MediaNotFoundError("missing")])
        self.assertIsNone(await audio.request_streamdetails(candidates, NS(media_type=MediaType.TRACK)))
        self.assertIsNone(await audio.request_streamdetails([], NS(media_type=MediaType.TRACK)))

    async def test_existing_rate_limit_priority_and_audio_errors_are_preserved(self):
        limited = RateLimited("slow down")
        audio, candidates = audio_fixture([LoginFailed("sign in"), limited])
        with self.assertRaises(RateLimited) as caught:
            await audio.request_streamdetails(candidates, NS(media_type=MediaType.TRACK))
        self.assertIs(caught.exception, limited)
        error = AudioError("decoder failed")
        audio, candidates = audio_fixture([error])
        with self.assertRaises(AudioError) as caught:
            await audio.request_streamdetails(candidates, NS(media_type=MediaType.TRACK))
        self.assertIs(caught.exception, error)

    async def test_full_resolver_failure_does_not_mark_queue_item_unavailable(self):
        selection, candidates = audio_fixture([LoginFailed(ERR_PROFILE_AUTH_FAILED)])
        selection.get_streamdetail_candidates = Mock(return_value=candidates)
        audio = StreamsAudio.__new__(StreamsAudio)
        audio.mass = selection.mass
        audio.logger = Mock()
        audio._source_selection = selection
        item = NS(
            queue_id="speaker", queue_item_id="next", uri="library://track/1",
            name="Fixture", streamdetails=None, available=True, origin=None,
            media_item=NS(provider_mappings=set(), media_type=MediaType.TRACK),
        )
        ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.get = lambda _queue: NS(queue_id="speaker")
        ctrl.index_by_id = lambda *_args: 0
        ctrl._get_next_index = lambda _queue, index: 1 if index == 0 else None
        ctrl.get_item = lambda *_args: item
        ctrl._get_resume_position = AsyncMock(return_value=0)
        async def load(_item, **_kwargs):
            return await audio._get_stream_details(_item, 0, False, False, None)

        ctrl._load_item = AsyncMock(side_effect=load)
        with (
            patch("music_assistant.controllers.streams.audio.playback_sources",
                  return_value=NS(allowed=None, preferred=[], stand_ins=[])),
            patch("music_assistant.controllers.streams.audio.read_stream_source_policy",
                  return_value=NS(upgrade_below=None)),
            self.assertRaises(ResourceTemporarilyUnavailable),
        ):
            await ctrl.load_next_queue_item("speaker", "current")
        self.assertTrue(item.available)
        ctrl._load_item.assert_awaited_once()

    async def test_genuinely_missing_next_item_is_still_marked_unavailable(self):
        ctrl = PlayerQueuesController.__new__(PlayerQueuesController)
        ctrl.logger = Mock()
        ctrl.get = lambda _queue: NS(queue_id="speaker")
        ctrl.index_by_id = lambda *_args: 0
        ctrl._get_next_index = lambda _queue, index: 1 if index == 0 else None
        item = NS(queue_item_id="next", available=True, name="Missing", uri="library://track/1")
        ctrl.get_item = lambda *_args: item
        ctrl._get_resume_position = AsyncMock(return_value=0)
        ctrl._load_item = AsyncMock(side_effect=MediaNotFoundError("gone"))
        with self.assertRaises(QueueEmpty):
            await ctrl.load_next_queue_item("speaker", "current")
        self.assertFalse(item.available)


if __name__ == "__main__":
    unittest.main()

"""Hydrate sparse UI audiobook chapters without replacing identity or progress."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from music_assistant_models.media_items import Audiobook

from music_assistant.models.music_provider import PROVIDER_FETCH_ERRORS

if TYPE_CHECKING:
    from logging import Logger

    from music_assistant.mass import MusicAssistant


async def hydrate_audiobook_chapters(
    mass: MusicAssistant, book: Audiobook, logger: Logger
) -> Audiobook:
    """Copy only missing chapters from the exact same URI, before enqueueing.

    Keep ordinary chapterless/unavailable-metadata playback working. The caller
    still resolves progress for its explicit playback user; no fetched bookmark,
    alternate provider identity, queue state or playback action is adopted here.
    """
    if book.metadata.chapters:
        return book
    uri = book.uri
    try:
        full = await mass.music.get_item_by_uri(uri, allow_update_metadata=False)
    except PROVIDER_FETCH_ERRORS:
        # Provider exception text can contain private URLs; never include it.
        logger.warning("Could not load audiobook chapters; keeping existing playback item")
        return book
    if not isinstance(full, Audiobook) or full.uri != uri or book.uri != uri:
        logger.warning("Audiobook chapter lookup identity mismatch; keeping existing playback item")
        return book
    if not full.metadata.chapters:
        return book
    return replace(
        book,
        metadata=replace(
            book.metadata,
            chapters=[replace(chapter) for chapter in full.metadata.chapters],
        ),
    )

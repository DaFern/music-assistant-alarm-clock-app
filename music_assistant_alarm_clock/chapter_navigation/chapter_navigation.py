"""Offline review candidate. No network, HA imports, credentials or state writes.

The executor MUST provide an atomic, deduplicated compare-and-seek operation.
This module deliberately has no fallback to an unconditional seek.
"""

from dataclasses import dataclass
import math
import re

MAX_CHAPTERS = 2000
SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
CREDITS = {
    "opening credit", "opening credits", "end credit", "end credits",
    "closing credit", "closing credits",
}
LABEL = re.compile(r"^chapter\s+(.+?)(?:\s+[-–—]\s*.*|\s*[:.]\s*.*)?$", re.I)


class NavigationError(ValueError):
    """Safe user-facing rejection; no provider exception text."""


def _seconds(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise NavigationError("Invalid chapter timing.")
    if not math.isfinite(value) or value < 0:
        raise NavigationError("Invalid chapter timing.")
    return float(value)


def number(value):
    """Accept Alexa's resolved digits, and explicit English labels up to 99."""
    if isinstance(value, bool):
        raise NavigationError("Please say a chapter number.")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        text = " ".join(value.casefold().replace("-", " ").split())
        if re.fullmatch(r"[0-9]{1,4}", text):
            result = int(text)
        elif text in SMALL:
            result = SMALL.index(text)
        elif text in TENS[2:]:
            result = TENS.index(text) * 10
        else:
            pieces = text.split()
            if (len(pieces) == 2 and pieces[0] in TENS[2:]
                    and pieces[1] in SMALL[1:10]):
                result = TENS.index(pieces[0]) * 10 + SMALL.index(pieces[1])
            else:
                raise NavigationError("Please say a chapter number.")
    else:
        raise NavigationError("Please say a chapter number.")
    if not 1 <= result <= MAX_CHAPTERS:
        raise NavigationError("Please say a valid chapter number.")
    return result


@dataclass(frozen=True)
class Chapter:
    number: int
    name: str
    start: float
    end: float


def timeline(rows, duration):
    """Validate normalized chapter dictionaries; never infer numbers by index.

    Explicitly labelled chapters are required. Unnumbered non-credit sections
    fail closed, rather than silently shifting chapter numbering.
    """
    total = _seconds(duration)
    if total <= 0 or not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= MAX_CHAPTERS:
        raise NavigationError("This book has no usable chapter list.")
    previous_end = 0.0
    previous_start = -1.0
    seen = set()
    result = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise NavigationError("This book has no usable chapter list.")
        name = " ".join(row["name"].split())
        start, end = _seconds(row.get("start")), _seconds(row.get("end"))
        if start <= previous_start or start < previous_end or not start < end <= total:
            raise NavigationError("This book has invalid chapter timings.")
        previous_start, previous_end = start, end
        if name.casefold() in CREDITS:
            continue
        match = LABEL.fullmatch(name)
        if not match:
            raise NavigationError("This book does not have clear chapter numbers.")
        chapter_number = number(match[1])
        if chapter_number in seen:
            raise NavigationError("This book has ambiguous chapter numbers.")
        seen.add(chapter_number)
        result.append(Chapter(chapter_number, name, start, end))
    if not result:
        raise NavigationError("This book has no numbered chapters.")
    return tuple(result)


@dataclass(frozen=True)
class Snapshot:
    """Trusted backend snapshot, not Alexa-supplied queue/account identifiers."""

    player_id: str
    queue_id: str
    queue_item_id: str
    media_uri: str
    account_id: str
    authorized_account_id: str
    generation: str
    state: str
    active: bool
    media_type: str
    position: float
    duration: float
    chapters: tuple


@dataclass(frozen=True)
class SeekPlan:
    expected: Snapshot
    chapter: Chapter
    position: int


def plan(snapshot, action, chapter_number=None):
    if (not snapshot.active or snapshot.state != "playing"
            or snapshot.media_type != "audiobook"):
        raise NavigationError("There is no Music Assistant audiobook playing.")
    if any(not isinstance(x, str) or not x for x in (
            snapshot.player_id, snapshot.queue_id, snapshot.queue_item_id,
            snapshot.media_uri, snapshot.account_id, snapshot.authorized_account_id,
            snapshot.generation)):
        raise NavigationError("The current playback cannot be verified.")
    if snapshot.account_id != snapshot.authorized_account_id:
        raise NavigationError("This audiobook belongs to a different listening account.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+://audiobook/[^\s?#]+", snapshot.media_uri):
        raise NavigationError("The current playback is not an audiobook.")
    position, duration = _seconds(snapshot.position), _seconds(snapshot.duration)
    if position >= duration:
        raise NavigationError("The current playback position is invalid.")
    chapters = timeline(snapshot.chapters, duration)
    if action == "number":
        requested = number(chapter_number)
        target = next((c for c in chapters if c.number == requested), None)
    elif action in ("next", "previous") and chapter_number is None:
        current = next((i for i, c in enumerate(chapters)
                        if c.start <= position < c.end), None)
        if current is None:
            # Opening credits may advance to chapter one, never backwards.
            target = chapters[0] if action == "next" and position < chapters[0].start else None
        else:
            index = current + (1 if action == "next" else -1)
            target = chapters[index] if 0 <= index < len(chapters) else None
    else:
        raise NavigationError("Please say next chapter, previous chapter, or a chapter number.")
    if target is None:
        raise NavigationError("That chapter is not available in this book.")
    # MA accepts integer seconds. Ceil rather than floor: never seek into the
    # previous chapter. Reject an exceptionally short chapter without a valid
    # integer position inside it.
    seek_to = math.ceil(target.start)
    if not target.start <= seek_to < target.end:
        raise NavigationError("This chapter cannot be selected precisely.")
    return SeekPlan(snapshot, target, seek_to)


async def navigate(backend, device_id, request_id, action, chapter_number=None):
    """Executable coordinator using a trusted, deliberately unimplemented port.

    backend.snapshot_for_device resolves an existing authenticated pairing,
    account and fresh queue state. No player/URI/account is accepted from ASK.
    compare_and_seek must compare generation, account, item, URI and state
    under the queue lock and deduplicate request_id before issuing ONE seek.
    A false result means nothing was changed. Never retry an uncertain error.
    """
    if (not isinstance(device_id, str) or not 1 <= len(device_id) <= 1024
            or not isinstance(request_id, str) or not 1 <= len(request_id) <= 1024):
        raise NavigationError("The voice request could not be verified.")
    if not getattr(backend, "atomic_chapter_seek", False):
        raise NavigationError("Chapter control is not connected yet.")
    snapshot = await backend.snapshot_for_device(device_id)
    if snapshot is None:
        raise NavigationError("There is no Music Assistant audiobook playing.")
    selected = plan(snapshot, action, chapter_number)
    outcome = await backend.compare_and_seek(device_id, request_id, selected)
    if outcome not in ("applied", "duplicate"):
        raise NavigationError("Playback changed. Please try again.")
    return {"status": outcome, "chapter_number": selected.chapter.number,
            "chapter_name": selected.chapter.name, "position": selected.position}

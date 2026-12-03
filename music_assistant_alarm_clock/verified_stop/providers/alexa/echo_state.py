"""Read-only Echo observation support for the existing Alexa player model."""

from contextlib import contextmanager
import hashlib
import math
import re
import time
from urllib.parse import unquote, urlsplit

import aiohttp
from music_assistant_models.enums import PlaybackState

MAX_AGE = 120
MAX_OFFSET = 604800000
RETRY_DELAY = 60


def stream_key(token):
    """Hash the full flow identity, excluding the codec rewritten by the skill."""
    if not isinstance(token, str) or not 1 <= len(token) <= 8192:
        return None
    try:
        parsed = urlsplit(token)
        if parsed.scheme and parsed.scheme not in {"http", "https"}:
            return None
        parts = parsed.path.strip("/").split("/")
        if len(parts) != 5 or parts[0] != "flow":
            return None
        parts = [unquote(part) for part in parts]
        if any(
            not part or "/" in part or "\\" in part
            or any(ord(char) < 32 or ord(char) == 127 for char in part)
            for part in parts
        ):
            return None
        stem, separator, codec = parts[-1].rpartition(".")
        if (
            not separator or codec not in {"mp3", "flac", "aac", "wav", "ogg", "pcm"}
            or stem != parts[2]
        ):
            return None
        parts[-1] = stem
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()
    except (ValueError, TypeError):
        return None


def finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


async def get_playback_state(provider, player_id):
    """Missing/old/unreachable companion endpoints change no player state."""
    now = provider.mass.loop.time()
    if now < getattr(provider, "_echo_state_retry_at", 0):
        return None
    base = str(provider.get_setup_value("api_url") or "")
    username = provider.get_setup_value("api_username")
    password = provider.get_setup_value("api_password")
    auth = (
        aiohttp.BasicAuth(str(username), str(password))
        if username is not None and password is not None else None
    )
    try:
        async with provider.mass.http_session.get(
            base.rstrip("/") + "/alexa/playback-state",
            params={"player_id": player_id}, auth=auth,
            timeout=aiohttp.ClientTimeout(total=5), allow_redirects=False,
        ) as response:
            if response.status != 200:
                provider._echo_state_retry_at = now + RETRY_DELAY
                return None
            result = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError):
        provider._echo_state_retry_at = now + RETRY_DELAY
        return None
    except (ValueError, TypeError):
        return None
    return result if isinstance(result, dict) else None


class EchoPlaybackState:
    def __init__(self):
        self.generation = 0
        self.in_progress = 0
        self.command_completed_at = -math.inf
        self.last_report = None
        self.last_observed_at = -math.inf
        self.paused_position_reliable = False

    @contextmanager
    def command(self):
        self.generation += 1
        self.in_progress += 1
        self.paused_position_reliable = False
        try:
            yield
        finally:
            self.in_progress -= 1
            self.generation += 1
            self.command_completed_at = time.time()

    def select(self, report, *, player_id, expected_url, current_url,
               generation, requested_at, current_state):
        """Select a fresh observation, never a playback action."""
        if (
            self.in_progress or generation != self.generation
            or current_state == PlaybackState.IDLE
            or current_url != expected_url
            or not isinstance(report, dict) or report.get("current") is not True
            or report.get("playerId") != player_id
        ):
            return None
        expected_key = stream_key(expected_url)
        if expected_key is None or report.get("streamKey") != expected_key:
            return None
        offset = report.get("offsetMs")
        age = report.get("ageSeconds")
        observed = report.get("observedAt")
        identity = report.get("reportId")
        grace = report.get("recoveryGraceSeconds", 0)
        activity = report.get("activity")
        if (
            isinstance(offset, bool) or not isinstance(offset, int)
            or not 0 <= offset <= MAX_OFFSET
            or not finite(age) or not 0 <= age <= MAX_AGE
            or not finite(observed) or observed <= self.last_observed_at
            or not isinstance(identity, str) or not re.fullmatch("[a-f0-9]{64}", identity)
            or identity == self.last_report or not finite(grace) or not 0 <= grace <= 24
            or activity not in {"PLAYING", "STOPPED"}
            or requested_at - age < self.command_completed_at
            or activity == "STOPPED" and grace > 0
        ):
            return None
        state = PlaybackState.PAUSED if activity == "STOPPED" else PlaybackState.PLAYING
        self.last_report = identity
        self.last_observed_at = observed
        self.paused_position_reliable = state == PlaybackState.PAUSED
        # A stopped clock freezes at the reported offset, not offset + report age.
        anchor = time.time() if state == PlaybackState.PAUSED else time.time() - age
        return state, offset / 1000, anchor

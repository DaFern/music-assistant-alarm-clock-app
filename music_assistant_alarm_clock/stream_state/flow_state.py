"""Withdraw only a direct Echo flow's unconfirmed MA state, never device playback."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlsplit

from music_assistant_models.enums import MediaType, PlaybackState

from music_assistant.constants import ATTR_ANNOUNCEMENT_IN_PROGRESS
from music_assistant.providers.alexa.echo_state import stream_key

GRACE_SECONDS = 45.0


@dataclass
class MissingFlow:
    """An in-memory lease for one absent delivery, not a physical playback report."""

    data: Any
    media: Any
    log: Any
    url: str
    generation: int
    total: float
    elapsed: float
    deadline: float


def _finite(value: Any) -> bool:
    try:
        return (
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and value >= 0
        )
    except OverflowError:
        return False


def _stream_bound(queues: Any, queue_id: str, data: Any) -> float | None:
    """Bound outstanding stream-time without mistaking partial audio for a full play."""
    if data.flow_audio_written_session != data.session_id:
        return 0.0
    if not data.flow_mode_stream_log:
        return None
    total = 0.0
    for entry in data.flow_mode_stream_log:
        seconds = entry.seconds_streamed
        if seconds is None:
            item = queues.get_item(queue_id, entry.queue_item_id)
            duration = item.duration if item is not None else None
            speed = item.extra_attributes.get("playback_speed", 1.0) if item else None
            if not _finite(duration) or duration == 0 or not _finite(speed) or speed == 0:
                return None
            # The partial producer has no final playlog length. A full item, without
            # subtracting its seek offset or a speed-up, is a conservative upper bound.
            seconds = duration / min(speed, 1.0)
        if not _finite(seconds):
            return None
        total += seconds
    return total if _finite(total) else None


def reconcile_missing_flow(player: Any, generation: int, expected_url: str) -> bool:
    """Retire an unconfirmed local session after its transport and grace have ended."""
    watch = getattr(player, "_missing_flow", None)
    player._missing_flow = None
    queues = getattr(player.mass, "player_queues", None)
    streams = getattr(player.mass, "streams", None)
    if queues is None or streams is None:
        return False
    data = queues.queue_data_or_none(player.player_id)
    media = player._attr_current_media
    if (
        data is None
        or data.session_id is None
        or generation != player._echo_reports.generation
        or player._echo_reports.in_progress
        or expected_url != player._last_stream_url
        or media is None
        or media.media_type == MediaType.ANNOUNCEMENT
        or media.source_id not in (player.player_id, None)
        or player.extra_data.get(ATTR_ANNOUNCEMENT_IN_PROGRESS)
        or player._attr_playback_state != PlaybackState.PLAYING
        or player.state.playback_state != PlaybackState.PLAYING
        or not data.queue.active
        or data.queue.ended
        or data.queue.state != PlaybackState.PLAYING
        or data.transitioning
        or data.play_action_refcount
        or data.profile_committing
        or player.state.active_source not in (player.player_id, None)
        or player.state.active_group
        or player.state.synced_to
        or player.state.group_members
        or queues.mass.players.get_player(player.player_id) is not player
        or stream_key(expected_url) is None
    ):
        return False
    path = [unquote(part) for part in urlsplit(expected_url).path.strip("/").split("/")]
    session_id = data.session_id
    if path[1] != session_id or path[2] != player.player_id:
        return False
    # Missing registry evidence is not proof that a transport disappeared. Any
    # response of this session protects it, including another consumer/reconnect.
    opened = getattr(streams, "_open_item_streams", None)
    if not isinstance(opened, dict) or any(
        session == session_id for session, _request in opened.get(player.player_id, ())
    ):
        return False
    total = _stream_bound(queues, player.player_id, data)
    elapsed = player.corrected_elapsed_time
    if total is None or not _finite(elapsed):
        return False
    now = time.monotonic()
    if (
        watch is None
        or watch.data is not data
        or watch.media is not media
        or watch.log is not data.flow_mode_stream_log
        or watch.url != expected_url
        or watch.generation != generation
        or watch.total != total
        or elapsed < watch.elapsed
    ):
        player._missing_flow = MissingFlow(
            data, media, data.flow_mode_stream_log, expected_url, generation,
            total, elapsed, now + GRACE_SECONDS + max(0.0, total - elapsed),
        )
        return False
    if now < watch.deadline:
        player._missing_flow = watch
        return False
    # This is loss of *MA's delivery confirmation*, not a device Stop or proof
    # that native Echo audio stopped. Retire before publishing Idle so pending
    # flow-completion/recovery tasks cannot restart the abandoned session.
    data.flow_state_unconfirmed = session_id
    queues._end_session(data, session_id)
    with player._echo_reports.command():
        player._last_stream_url = None
        player._last_meta_checksum = None
        player._attr_current_media = None
        player._attr_elapsed_time_last_updated = time.time()
        player._attr_playback_state = PlaybackState.IDLE
        player.update_state()
    player.logger.warning(
        "Withdrawing unconfirmed MA flow state for %s: no active delivery or "
        "accepted Echo feedback after buffered-audio grace; native playback is unknown",
        player.player_id,
    )
    return True

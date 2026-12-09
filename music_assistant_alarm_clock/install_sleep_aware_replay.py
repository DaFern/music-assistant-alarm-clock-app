"""Build-only, exact-source update after all existing .9 overlays."""

import ast
import hashlib
import importlib.util
from pathlib import Path

BEFORE = "8326e4696e169b32997bb560158bc76a32626bc939b8e3e1f4a5b86c0217c274"
AFTER = "54cfb163d048775e1f4b965dd6f84fe21ba3d0f93d457cd5c8996dc3b9008c60"
METHOD_UPDATES = {
    "alarm_capabilities": "cb169a08f21f7bfd1024b1d36160b9f612cbaf7edbd74e6899edf5b01494e0e6",
    "alarm_control": "7370e647462e4e79a3e5145b6bf9805874980257106aa956ebc414e8bb09b2ed",
    "_capture_alarm_external_command": "cba443c376a6f4952e32c70c377210ba0f3576204e8ac5d171ccfce385df3447",
}
EDITS = (
    (
        '                "stalled_playback_recovery",\n',
        '                "stalled_playback_recovery",\n'
        '                "sleep_aware_replay",\n',
    ),
    (
        '        self, queue_id: str, run_id: str, action: str, volume_level: int | None = None,\n'
        '        queue_modes: dict[str, Any] | None = None,\n'
        '    ) -> dict[str, Any]:\n',
        '        self, queue_id: str, run_id: str, action: str, volume_level: int | None = None,\n'
        '        queue_modes: dict[str, Any] | None = None,\n'
        '        stop_sequence: int | None = None,\n'
        '    ) -> dict[str, Any]:\n',
    ),
    (
        '        if action not in ("status", "snooze", "restart", "recover", "stop", "restore_modes"):\n'
        '            raise InvalidDataError("Unknown alarm action")\n',
        '        if action not in ("status", "snooze", "restart", "recover", "replay", "stop", "restore_modes"):\n'
        '            raise InvalidDataError("Unknown alarm action")\n'
        '        if stop_sequence is not None and (\n'
        '                action != "replay" or type(stop_sequence) is not int or stop_sequence < 0):\n'
        '            raise InvalidDataError("Replay requires an exact speaker Stop sequence")\n',
    ),
    (
        '        if action in ("status", "restart", "recover") and segment and segment.get("command_pending") is True:\n'
        '            return {"protocol": 2, "owned": False, "command_pending": True}\n',
        '        if action in ("status", "restart", "recover", "replay") and segment and segment.get("command_pending") is True:\n'
        '            return {"protocol": 2, "owned": False, "command_pending": True}\n'
        '        if action == "replay":\n'
        '            return await self._alarm_replay(queue_id, run_id, stop_sequence)\n',
    ),
    (
        '            return {"protocol": 2, "owned": False, "dismiss_requested": True}\n',
        '            return {"protocol": 2, "owned": False, "dismiss_requested": True,\n'
        '                    "stop_sequence": segment.get("stop_sequence", 0)}\n',
    ),
    (
        '            if (owner and current.queue_item_id == owner["item_id"]\n',
        '            if (owner and not segment.get("command_pending") and current.queue_item_id == owner["item_id"]\n',
    ),
    (
        '                segment["command_pending"] = True\n',
        '                segment.update(owner)\n'
        '                segment.update(command_pending=True, stop_session_id=data.session_id,\n'
        '                               stop_sequence=segment.get("stop_sequence", 0) + 1)\n',
    ),
)
REPLAY = '''    async def _alarm_replay(
        self, queue_id: str, run_id: str, stop_sequence: int | None,
    ) -> dict[str, Any]:
        """Replay one confirmed Stop, never a new source/session or uncertain send."""
        mixer = self.mass.streams.audio.briefings
        data = self._queue_data[queue_id]
        key = (queue_id, run_id)
        segment = mixer.alarm_segments.get(key)
        player = self.mass.players.get_player(queue_id)
        current = data.queue.current_item
        owner = mixer.owner(queue_id, run_id, data.session_id)
        explicit = bool(segment and segment.get("dismiss_requested") is True)
        legacy_pause = bool(owner and data.queue.state == PlaybackState.PAUSED
                            and player and player.state.playback_state == PlaybackState.PAUSED)
        sequence = segment.get("stop_sequence", 0) if segment else None
        if (segment is None or key in mixer.alarm_releases
                or type(stop_sequence) is not int or stop_sequence != sequence
                or segment.get("replayed_stop") == sequence
                or not (explicit or legacy_pause)
                or player is None or not player.state.available
                or current is None or current.queue_item_id != segment["item_id"]
                or not any(item.queue_item_id == segment["item_id"] for item in data.items)
                or (explicit and data.session_id not in (None, segment.get("stop_session_id")))
                or player.state.active_source not in (None, queue_id)
                or player.state.active_group or player.state.synced_to
                or player.state.type == PlayerType.GROUP
                or len(player.state.group_members or ()) > 1):
            return {"protocol": 2, "owned": False, "replayed": False}
        actual = player.state.volume_level
        if type(actual) is not int or not 0 <= actual <= 100:
            raise InvalidDataError("Check the speaker volume before replaying its alarm")
        if owner is not None:
            segment.update(owner)
        if actual != segment["volume_level"]:
            segment.update(volume_level=actual, ramp_suspended=True, original_volume=None)
        # Consume this Stop before any await; a lost/failed response cannot replay twice.
        # An explicit command proves intent even if the device's state report lags.
        # Passive idle/playing alone never authorizes replay or bypasses session checks.
        segment["replayed_stop"] = sequence
        mixer.cancel(queue_id, run_id)
        await self._play_index(queue_id, segment["item_id"], 0, False, briefing_owner=segment)
        if segment.get("stop_sequence", 0) == sequence and not segment.get("command_pending"):
            segment["dismiss_requested"] = False
        segment.pop("zero_progress", None)
        return {"protocol": 2, "owned": True, "state": data.queue.state.value, "replayed": True}

'''


def transform(source):
    """Require every insertion anchor once; keep all unrelated overlay bytes."""
    for old, new in EDITS:
        if source.count(old) != 1:
            raise RuntimeError("Sleep-aware replay anchor changed")
        source = source.replace(old, new, 1)
    anchor = "    async def _alarm_recover(\n"
    if source.count(anchor) != 1 or "    async def _alarm_replay(" in source:
        raise RuntimeError("Sleep-aware replay helper anchor changed")
    return source.replace(anchor, REPLAY + anchor, 1)


def candidate(raw):
    if hashlib.sha256(raw).hexdigest() != BEFORE:
        raise RuntimeError("Expected complete .9 controller before sleep-aware update")
    result = transform(raw.decode())
    compile(ast.parse(result), "controller.py", "exec")
    if hashlib.sha256(result.encode()).hexdigest() != AFTER:
        raise RuntimeError("Sleep-aware replay output hash mismatch")
    return result


def main():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    path = Path(spec.origin).parent / "controllers/player_queues/controller.py"
    result = candidate(path.read_bytes())
    path.write_text(result)
    print("Installed sleep-aware replay controller:", AFTER)


if __name__ == "__main__":
    main()

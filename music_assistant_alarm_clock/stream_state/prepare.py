"""Preview a local stream-state candidate against a frozen .16 package, never a live app."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {
    "providers/alexa/__init__.py",
    "providers/alexa/flow_state.py",
    "controllers/streams/audio.py",
    "controllers/player_queues/controller.py",
    "controllers/player_queues/state.py",
    "controllers/player_queues/playback_tracker.py",
}

EDITS = {
    "providers/alexa/__init__.py": [
        (
            "from music_assistant.providers.alexa.echo_state import EchoPlaybackState, get_playback_state\n",
            "from music_assistant.providers.alexa.echo_state import EchoPlaybackState, get_playback_state\n"
            "from music_assistant.providers.alexa.flow_state import reconcile_missing_flow\n",
        ),
        (
            "        ):\n            return\n        generation = self._echo_reports.generation\n",
            "        ):\n            self._missing_flow = None\n            return\n"
            "        generation = self._echo_reports.generation\n",
        ),
        (
            "        if selected is None:\n            return\n"
            "        state, position, anchor = selected\n",
            "        if selected is None:\n"
            "            reconcile_missing_flow(self, generation, expected_url)\n"
            "            return\n"
            "        self._missing_flow = None\n"
            "        state, position, anchor = selected\n",
        ),
    ],
    "controllers/streams/audio.py": [
        (
            "    AudioError,\n    InvalidDataError,\n    MediaNotFoundError,\n",
            "    AudioError,\n    InvalidDataError,\n    LoginFailed,\n    MediaNotFoundError,\n",
        ),
        (
            "        last_audio_error: AudioError | None = None\n"
            "        temporary_error: RateLimited | RetriesExhausted | None = None\n",
            "        last_audio_error: AudioError | None = None\n"
            "        authentication_error: LoginFailed | None = None\n"
            "        temporary_error: RateLimited | RetriesExhausted | None = None\n",
        ),
        (
            "            except MusicAssistantError as err:\n"
            "                self.logger.warning(\"%s\", err)\n",
            "            except LoginFailed as err:\n"
            "                authentication_error = err\n"
            "                self.logger.warning(\"%s\", err)\n"
            "            except MusicAssistantError as err:\n"
            "                self.logger.warning(\"%s\", err)\n",
        ),
        (
            "        if last_audio_error is not None:\n            raise last_audio_error\n",
            "        if authentication_error is not None:\n"
            "            # An account can be reauthorized; its tracks are not missing.\n"
            "            # Preserve existing temporary-failure handling and its message.\n"
            "            raise ResourceTemporarilyUnavailable(str(authentication_error)) "
            "from authentication_error\n"
            "        if last_audio_error is not None:\n            raise last_audio_error\n",
        ),
    ],
    "controllers/player_queues/state.py": [
        (
            "    flow_audio_written_session: str | None = None\n",
            "    flow_audio_written_session: str | None = None\n"
            "    # Retired after delivery confirmation was lost, not a natural completion.\n"
            "    flow_state_unconfirmed: str | None = None\n",
        ),
    ],
    "controllers/player_queues/controller.py": [
        (
            "            queue_data.flow_audio_written_session = None\n",
            "            queue_data.flow_audio_written_session = None\n"
            "            queue_data.flow_state_unconfirmed = None\n",
        ),
    ],
    "controllers/player_queues/playback_tracker.py": [
        (
            "        queue.state = (\n"
            "            player.state.playback_state or PlaybackState.IDLE\n",
            "        previous_queue_state = queue.state\n"
            "        queue.state = (\n"
            "            player.state.playback_state or PlaybackState.IDLE\n",
        ),
        (
            "        # update current item/index from player report\n",
            "        if (\n"
            "            queue_data.flow_state_unconfirmed is not None\n"
            "            and queue_data.session_id is None\n"
            "            and queue.state == PlaybackState.IDLE\n"
            "        ):\n"
            "            # Missing transport confirmation is not an observed track end.\n"
            "            # Keep the parked item/clock and do not credit, finish, refill,\n"
            "            # or automatically resume this queue from an inferred Idle.\n"
            "            if queue_data.prev_state is not None:\n"
            "                queue_data.prev_state[\"state\"] = PlaybackState.IDLE\n"
            "            if previous_queue_state != queue.state:\n"
            "                self.signal_update(queue_id)\n"
            "            return\n"
            "        # update current item/index from player report\n",
        ),
    ],
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def checked(source: Path, name: str, *, missing: bool = False) -> Path:
    """Reject paths that leave the source package, links and unexpected file types."""
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".py":
        raise ValueError(f"Unsafe candidate module: {name}")
    path = source / relative
    for parent in (path, *path.parents):
        if parent == source.parent:
            break
        if parent.is_symlink():
            raise ValueError(f"Linked candidate source: {name}")
    if path.exists() and not path.is_file() or not missing and not path.is_file():
        raise ValueError(f"Missing/invalid candidate source: {name}")
    return path


def transform(source: Path, recipe: Path = ROOT) -> dict[Path, bytes]:
    """Preflight the complete input and candidate set without writing anything."""
    manifest = json.loads((recipe / "manifest.json").read_text())
    if set(manifest["files"]) != FILES or set(manifest["preserve"]) & FILES:
        raise ValueError("Unexpected stream-state recipe scope")
    if sha((recipe / "flow_state.py").read_bytes()) != manifest["helper_sha256"]:
        raise ValueError("Candidate helper checksum mismatch")
    replacements = {}
    for name, record in manifest["files"].items():
        path = checked(source, name, missing=record["before"] is None)
        raw = path.read_bytes() if path.exists() else None
        if (sha(raw) if raw is not None else None) != record["before"]:
            raise ValueError(f"Stream-state input mismatch: {name}")
        if raw is None:
            if name != "providers/alexa/flow_state.py":
                raise ValueError("Unexpected new candidate module")
            candidate = (recipe / "flow_state.py").read_bytes()
        else:
            text = raw.decode()
            for old, new in EDITS[name]:
                if text.count(old) != 1:
                    raise ValueError(f"Non-unique stream-state edit: {name}")
                text = text.replace(old, new, 1)
            candidate = text.encode()
        if sha(candidate) != record["after"]:
            raise ValueError(f"Stream-state output mismatch: {name}")
        compile(candidate, name, "exec", dont_inherit=True)
        replacements[path] = candidate
    for name, digest in manifest["preserve"].items():
        if sha(checked(source, name).read_bytes()) != digest:
            raise ValueError(f"Preserved module changed: {name}")
    return replacements


def main() -> None:
    """Apply only to an explicitly supplied disposable package in the approved cache."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    original = args.source.absolute()
    source = args.source.resolve()
    if original != source or Path("/data/v2/cache/opencode") not in source.parents:
        parser.error("Use a disposable, non-linked package under /data/v2/cache/opencode")
    candidates = transform(source)
    if args.apply:
        for path, raw in candidates.items():
            path.write_bytes(raw)
        for path, raw in candidates.items():
            if path.read_bytes() != raw:
                raise RuntimeError(f"Candidate read-back mismatch: {path.name}")
    print(json.dumps({"applied": args.apply, "modules": sorted(
        str(p.relative_to(source)) for p in candidates
    ), "scope": "local preparation only; no release wiring or deployment"}, indent=2))


if __name__ == "__main__":
    main()

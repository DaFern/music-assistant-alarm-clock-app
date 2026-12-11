"""Guarded playback-profile backport, preserving every prior add-on overlay."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


def transform(package: Path, manifest_path: Path | None = None) -> dict[Path, bytes]:
    """Validate the complete reviewed input set before returning any replacement."""
    manifest = json.loads(
        (manifest_path or Path(__file__).with_name("playback_profile.json")).read_text()
    )
    replacements: dict[Path, bytes] = {}
    for name, record in manifest["files"].items():
        path = package / name
        raw = path.read_bytes() if path.exists() else None
        actual = hashlib.sha256(raw).hexdigest() if raw is not None else None
        if actual != record["before"]:
            raise RuntimeError(f"Playback-profile input mismatch: {name}")
        if "content" in record:
            updated = record["content"]
        else:
            updated = raw.decode()
            for old, new in record["edits"]:
                if updated.count(old) != 1:
                    raise RuntimeError(f"Non-unique playback-profile edit: {name}")
                updated = updated.replace(old, new, 1)
        result = updated.encode()
        if hashlib.sha256(result).hexdigest() != record["after"]:
            raise RuntimeError(f"Playback-profile output mismatch: {name}")
        compile(result, str(path), "exec")
        replacements[path] = result
    return replacements


def main() -> None:
    """Install only inside a separately approved image build, never a running app."""
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    replacements = transform(Path(spec.origin).parent)
    for path, raw in replacements.items():
        path.write_bytes(raw)
    print(f"Verified playback-profile overlay: {len(replacements)} modules")


if __name__ == "__main__":
    main()

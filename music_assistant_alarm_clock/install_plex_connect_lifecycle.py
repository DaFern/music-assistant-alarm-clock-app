"""Build-only, whole-source-guarded Plex Connect lifecycle backport."""

import hashlib
import importlib.util
import json
from pathlib import Path

FILES = frozenset(
    ("mass.py", "providers/plex_connect/__init__.py", "providers/plex_connect/server.py")
)
MANIFEST = Path(__file__).with_name("plex_connect_lifecycle.json")


def candidate(raw, record, name):
    if hashlib.sha256(raw).hexdigest() != record["before"]:
        raise RuntimeError(f"Plex lifecycle input hash mismatch: {name}")
    text = raw.decode()
    for old, new in record["edits"]:
        if not old or text.count(old) != 1:
            raise RuntimeError(f"Plex lifecycle anchor mismatch: {name}")
        text = text.replace(old, new, 1)
    output = text.encode()
    if hashlib.sha256(output).hexdigest() != record["after"]:
        raise RuntimeError(f"Plex lifecycle output hash mismatch: {name}")
    compile(text, name, "exec")
    return output


def transform(root, manifest=None):
    if manifest is None:
        manifest = json.loads(MANIFEST.read_text())
    if set(manifest["files"]) != FILES:
        raise RuntimeError("Unexpected Plex lifecycle file set")
    root = root.resolve()
    result = {}
    for name, record in manifest["files"].items():
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise RuntimeError(f"Plex lifecycle source unavailable: {name}")
        result[path] = candidate(path.read_bytes(), record, name)
    return result


def main():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package unavailable")
    for path, output in transform(Path(spec.origin).parent).items():
        path.write_bytes(output)
        print(f"Installed Plex lifecycle source: {path.name} {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()

"""Build-only catalogue backport; validate every complete input before writing."""

import hashlib
import importlib.util
import json
from pathlib import Path

FILES = frozenset(
    (
        "models/music_provider.py",
        "providers/audiobookshelf/__init__.py",
        "providers/plex/__init__.py",
    )
)
MANIFEST = Path(__file__).with_name("catalogue_reconciliation.json")


def candidate(raw, record, name):
    """Reject unknown input, missing/duplicate anchors, syntax and output drift."""
    if hashlib.sha256(raw).hexdigest() != record["before"]:
        raise RuntimeError(f"Catalogue input hash mismatch: {name}")
    result = raw.decode("utf-8")
    for old, new in record["edits"]:
        if not old or result.count(old) != 1:
            raise RuntimeError(f"Catalogue anchor mismatch: {name}")
        result = result.replace(old, new, 1)
    output = result.encode("utf-8")
    if hashlib.sha256(output).hexdigest() != record["after"]:
        raise RuntimeError(f"Catalogue output hash mismatch: {name}")
    compile(result, name, "exec")
    return output


def transform(root, manifest=None):
    """Preflight all three modules without writing any of them."""
    if manifest is None:
        manifest = json.loads(MANIFEST.read_text())
    if set(manifest["files"]) != FILES:
        raise RuntimeError("Unexpected catalogue patch file set")
    root = root.resolve()
    result = {}
    for name, record in manifest["files"].items():
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise RuntimeError(f"Catalogue input path unavailable: {name}")
        result[path] = candidate(path.read_bytes(), record, name)
    return result


def main():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package unavailable")
    result = transform(Path(spec.origin).parent)
    for path, output in result.items():
        path.write_bytes(output)
        print(
            f"Installed catalogue reconciliation: {path.name} {hashlib.sha256(output).hexdigest()}"
        )


if __name__ == "__main__":
    main()

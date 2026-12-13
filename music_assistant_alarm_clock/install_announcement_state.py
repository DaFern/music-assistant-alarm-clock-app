"""Install the reviewed announcement-state overlay during an isolated image build only."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent


def patch_edits(text: str) -> dict[str, list[tuple[str, str]]]:
    """Read the reviewed unified diff as unique exact-text replacements."""
    lines = text.splitlines(keepends=True)
    edits: dict[str, list[tuple[str, str]]] = {}
    current: str | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("--- a/"):
            current = line.removeprefix("--- a/").rstrip("\n")
            index += 1
            if current in edits or index >= len(lines) or lines[index] != f"+++ b/{current}\n":
                raise ValueError("Invalid or duplicate announcement patch file")
            edits[current] = []
            index += 1
        elif line.startswith("@@ ") and current is not None:
            index += 1
            old: list[str] = []
            new: list[str] = []
            while index < len(lines) and not lines[index].startswith(("--- a/", "@@ ")):
                change = lines[index]
                if change.startswith(" "):
                    old.append(change[1:])
                    new.append(change[1:])
                elif change.startswith("-"):
                    old.append(change[1:])
                elif change.startswith("+"):
                    new.append(change[1:])
                else:
                    raise ValueError("Unsupported announcement patch line")
                index += 1
            if not old or old == new:
                raise ValueError("Empty announcement patch edit")
            edits[current].append(("".join(old), "".join(new)))
        else:
            raise ValueError("Unsupported announcement patch header")
    return edits


def transform(package: Path, recipe: Path | None = None) -> dict[Path, bytes]:
    """Validate every input and candidate before returning any replacement bytes."""
    recipe = recipe or ROOT / "announcement_state"
    preparation = runpy.run_path(str(recipe / "prepare.py"))
    manifest = preparation["load_recipe"](recipe)
    preparation["verify"](package, manifest, "before")
    edits = patch_edits((recipe / "announcement-state.patch").read_text())
    if set(edits) != set(manifest["files"]):
        raise ValueError("Announcement patch files disagree with manifest")
    candidates: dict[Path, bytes] = {}
    for name, record in manifest["files"].items():
        path = preparation["checked_path"](package, name)
        updated = path.read_text()
        for old, new in edits[name]:
            if updated.count(old) != 1:
                raise ValueError(f"Non-unique announcement edit: {name}")
            updated = updated.replace(old, new, 1)
        raw = updated.encode()
        if hashlib.sha256(raw).hexdigest() != record["after"]:
            raise ValueError(f"Announcement output mismatch: {name}")
        compile(raw, name, "exec", dont_inherit=True)
        candidates[path] = raw
    return candidates


def main() -> None:
    """Apply only in the separately approved Docker build, never a running app."""
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    package = Path(spec.origin).parent
    candidates = transform(package)
    for path, raw in candidates.items():
        path.write_bytes(raw)
    preparation = runpy.run_path(str(ROOT / "announcement_state/prepare.py"))
    manifest = preparation["load_recipe"]()
    preparation["verify"](package, manifest, "after")
    proof = {
        "base_release": manifest["base_release"],
        "patch_sha256": manifest["patch_sha256"],
        "files": {name: record["after"] for name, record in manifest["files"].items()},
        "preserved": manifest["preserve"],
    }
    destination = Path("/opt/announcement-state")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "BUILD_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"announcement_state_installed": proof}, sort_keys=True))


if __name__ == "__main__":
    main()

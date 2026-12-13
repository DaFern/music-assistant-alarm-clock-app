"""Check/apply a local announcement-state patch to a disposable .15 package only."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
FILES = {
    "models/player.py",
    "controllers/players/announcements.py",
    "providers/alexa/__init__.py",
}


def sha(path: Path) -> str:
    """Return a file checksum."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_recipe(root: Path = ROOT) -> dict:
    """Check the reviewed patch checksum and reject scope changes."""
    manifest = json.loads((root / "manifest.json").read_text())
    if sha(root / "announcement-state.patch") != manifest["patch_sha256"]:
        raise ValueError("Announcement-state patch checksum mismatch")
    if set(manifest["files"]) != FILES:
        raise ValueError("Announcement-state patch may change only its three reviewed modules")
    if set(manifest["preserve"]) & FILES:
        raise ValueError("Preserved modules must not overlap patched modules")
    for name in manifest["preserve"]:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or path.suffix != ".py":
            raise ValueError("Unsafe preserved module path")
    return manifest


def checked_path(source: Path, name: str) -> Path:
    """Refuse links, missing sources and paths outside the supplied package."""
    path = source / name
    if source.is_symlink() or not path.is_file():
        raise ValueError(f"Missing/linked package source: {name}")
    for parent in (path, *path.parents):
        if parent == source.parent:
            break
        if parent.is_symlink():
            raise ValueError(f"Linked package source: {name}")
    return path


def verify(source: Path, manifest: dict, state: str) -> None:
    """Verify exact .15 or candidate source and all preserved module hashes."""
    for name, record in manifest["files"].items():
        path = checked_path(source, name)
        if sha(path) != record[state]:
            raise ValueError(f"Announcement-state {state} source mismatch: {name}")
        compile(path.read_bytes(), name, "exec", dont_inherit=True)
    for name, digest in manifest["preserve"].items():
        if sha(checked_path(source, name)) != digest:
            raise ValueError(f"Preserved module changed: {name}")


def main() -> None:
    """Default to a non-mutating preview; never build, install or restart anything."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT or ROOT in source.parents or not (source / "models").is_dir():
        parser.error("Use a separate disposable .15 music_assistant source package")
    manifest = load_recipe()
    if args.verify_only:
        verify(source, manifest, "after")
    else:
        verify(source, manifest, "before")
        patch = str(ROOT / "announcement-state.patch")
        subprocess.run(["git", "apply", "--check", patch], cwd=source, check=True)
        if args.apply:
            subprocess.run(["git", "apply", patch], cwd=source, check=True)
            verify(source, manifest, "after")
    print(json.dumps({
        "scope": manifest["scope"],
        "patch_sha256": manifest["patch_sha256"],
        "files": sorted(manifest["files"]),
        "applied": args.apply,
        "verified_candidate": args.apply or args.verify_only,
    }, indent=2))


if __name__ == "__main__":
    main()

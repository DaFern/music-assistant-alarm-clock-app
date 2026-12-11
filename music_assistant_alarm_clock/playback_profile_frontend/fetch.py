"""Fetch a pinned public frontend tree into an empty disposable build directory."""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parent


def extract(raw: bytes, destination: Path) -> None:
    """Extract regular source files only, refusing path traversal and links."""
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Frontend destination must be empty")
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for member in archive.getmembers():
            parts = PurePosixPath(member.name).parts
            if not parts or member.name.startswith("/") or ".." in parts:
                raise ValueError("Unsafe frontend archive path")
            relative = parts[1:]
            if not relative:
                continue
            path = destination.joinpath(*relative)
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.extractfile(member).read())
            else:
                raise ValueError("Frontend archive must not contain links or special files")


def main() -> None:
    """Download and verify all source checksums before a patch/build can run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archive", type=Path, help="Use a local archive for offline replay")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text())
    commit = manifest["source_commit"]
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Expected an exact upstream source commit")
    if args.archive:
        raw = args.archive.read_bytes()
    else:
        request = urllib.request.Request(
            f"https://codeload.github.com/music-assistant/frontend/tar.gz/{commit}",
            headers={"User-Agent": "MusicAssistant-playback-profile-build"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
    extract(raw, args.destination)
    actual = {
        path.relative_to(args.destination).as_posix()
        for path in args.destination.rglob("*") if path.is_file()
    }
    if actual != set(manifest["source_files"]):
        raise ValueError("Frontend archive contains missing or unexpected source files")
    runpy.run_path(str(ROOT / "build.py"))["verify"](args.destination, manifest, "before")
    print(f"Verified complete frontend source {commit}", flush=True)


if __name__ == "__main__":
    main()

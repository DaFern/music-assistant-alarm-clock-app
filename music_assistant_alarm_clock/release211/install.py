"""Validate all release files before installing the 2.11.1 server overlay."""

import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def checked_path(root: Path, name: str) -> Path:
    path = Path(name)
    if (not name.startswith("music_assistant/") or ".." in path.parts
            or path.as_posix() != name):
        raise ValueError(f"Invalid overlay path: {name}")
    target = root.resolve() / path
    if target.is_symlink() or target.resolve() != target:
        raise ValueError(f"Linked overlay path: {name}")
    return target


def install(root: Path, overlay: Path) -> None:
    manifest = json.loads((HERE / "manifest.json").read_text())
    paths = {p.relative_to(overlay).as_posix() for p in overlay.rglob("*")
             if p.is_file() or p.is_symlink()}
    if not paths or paths != set(manifest["files"]):
        raise ValueError("Unexpected overlay scope")
    pending = {}
    for name, hashes in manifest["files"].items():
        target = checked_path(root, name)
        actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
        if actual != hashes["before"]:
            raise ValueError(f"Unexpected upstream source: {name}")
        content = checked_path(overlay, name).read_bytes()
        if hashlib.sha256(content).hexdigest() != hashes["after"]:
            raise ValueError(f"Unexpected overlay source: {name}")
        if name.endswith(".py"):
            compile(content, name, "exec")
        elif name.endswith(".json"):
            json.loads(content)
        pending[target] = content
    for target, content in pending.items():
        target.write_bytes(content)
        if target.read_bytes() != content:
            raise OSError(f"Overlay verification failed: {target}")


if __name__ == "__main__":
    if importlib.metadata.version("music-assistant") != "2.11.1":
        raise RuntimeError("Requires the official Music Assistant 2.11.1 image")
    if importlib.metadata.version("defusedxml") != "0.7.1":
        raise RuntimeError("Unexpected Plex Connect XML dependency")
    package = importlib.util.find_spec("music_assistant")
    if not package or not package.origin:
        raise RuntimeError("Missing server package")
    install(Path(package.origin).resolve().parent.parent, HERE / "overlay")

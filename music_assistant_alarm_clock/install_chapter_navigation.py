"""Install reviewed chapter control while BUILDING the existing add-on image.

The complete .4 controller/helper and pinned resolver must match before any writes.
No installer runs at container startup; private data and dependencies are untouched.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

ORIGINAL_SHA256 = {
    "controller.py": "121b8a5dccbf5e80ff6736e831a04451856ead77f9b5e56d9484b329de9fc797",
    "helpers.py": "62dec275cb61873bc3062edfa3af16f8de491fac9c61cfea7b5144ffa4f953d9",
    "media_resolver.py": "5996689a84e0df534e51eeabfdedc1b415dbbd843f425120df3fab9ad22e0192",
}
FILES = {
    "controller.py", "helpers.py", "chapter_control.py", "chapter_navigation.py",
    "media_resolver.py", "audiobook_metadata.py",
}
RESOLVER_REPLACEMENTS = (
    (
        "from music_assistant.controllers.player_queues.helpers import sort_tracks\n",
        "from music_assistant.controllers.player_queues.audiobook_metadata import "
        "hydrate_audiobook_chapters\n"
        "from music_assistant.controllers.player_queues.helpers import sort_tracks\n",
    ),
    (
        '            media_item = cast("Audiobook", media_item)\n'
        "            # the resume point set below already starts a finished book over\n",
        '            media_item = cast("Audiobook", media_item)\n'
        "            media_item = await hydrate_audiobook_chapters("
        "self.mass, media_item, self.logger)\n"
        "            # the resume point set below already starts a finished book over\n",
    ),
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def resolver_candidate(raw):
    """Apply only two unique edits to the separately hash-guarded resolver."""
    text = raw.decode("utf-8")
    for old, new in RESOLVER_REPLACEMENTS:
        if text.count(old) != 1:
            raise RuntimeError("Pinned audiobook resolver anchor changed")
        text = text.replace(old, new, 1)
    return text.encode("utf-8")


def install(package_root, overlay_root):
    """Validate all original/candidate sources and syntax before any writes."""
    target = Path(package_root) / "controllers/player_queues"
    overlay_root = Path(overlay_root)
    manifest = json.loads((overlay_root / "manifest.json").read_text())
    if set(manifest.get("files", {})) != FILES:
        raise RuntimeError("Unexpected chapter overlay manifest")
    if manifest.get("baseline") != ORIGINAL_SHA256:
        raise RuntimeError("Chapter manifest baseline disagrees with the pinned input guard")
    for name, expected in ORIGINAL_SHA256.items():
        path = target / name
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != expected:
            raise RuntimeError(f"Existing {name} changed; refusing stale chapter update")
    for name in FILES - ORIGINAL_SHA256.keys():
        if (target / name).exists() or (target / name).is_symlink():
            raise RuntimeError("Chapter modules already exist; refusing to overwrite")
    candidates = {}
    for name, expected in manifest["files"].items():
        if name == "media_resolver.py":
            raw = resolver_candidate((target / name).read_bytes())
        else:
            path = overlay_root / name
            if path.is_symlink() or not path.is_file():
                raise RuntimeError("Missing or linked chapter candidate")
            raw = path.read_bytes()
        if digest(raw) != expected:
            raise RuntimeError(f"Chapter candidate {name} hash changed")
        compile(raw, name, "exec", dont_inherit=True)
        candidates[name] = raw
    for name, raw in candidates.items():
        (target / name).write_bytes(raw)
    result = {name: digest((target / name).read_bytes()) for name in sorted(FILES)}
    if result != manifest["files"]:
        raise RuntimeError("Installed chapter verification failed")
    return result


def main():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    result = install(Path(spec.origin).parent, Path(__file__).parent / "chapter_navigation")
    print("Installed guarded chapter navigation:", json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

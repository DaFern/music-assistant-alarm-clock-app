"""Apply the two pinned .19 changes after the complete .18 image overlays."""
from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parent
FILES = json.loads((ROOT / "guarded_snooze.json").read_text())["files"]
CONTROLLER = "controllers/player_queues/controller.py"
MIXER = "helpers/one_shot_briefing.py"
if set(FILES) != {CONTROLLER, MIXER}:
    raise ValueError("Unexpected snooze patch scope")


def expected_digest(name, previous):
    if name not in FILES:
        return previous
    if FILES[name]["before"] != previous:
        raise ValueError(f"Incorrect .18 baseline: {name}")
    return FILES[name]["after"]


def transform(name, raw, *, reverse=False):
    record = FILES[name]
    before, after = ("after", "before") if reverse else ("before", "after")
    if hashlib.sha256(raw).hexdigest() != record[before]:
        raise ValueError(f"Unexpected snooze input: {name}")
    text = raw.decode()
    edits = record["edits"]
    for old, new in reversed(edits) if reverse else edits:
        if reverse:
            old, new = new, old
        if text.count(old) != 1:
            raise ValueError(f"Snooze anchor mismatch: {name}")
        text = text.replace(old, new, 1)
    output = text.encode()
    if hashlib.sha256(output).hexdigest() != record[after]:
        raise ValueError(f"Unexpected snooze output: {name}")
    compile(output, name, "exec")
    return output


def install(package):
    changes = {}
    for name in FILES:
        path = package / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Invalid snooze target: {name}")
        changes[path] = transform(name, path.read_bytes())
    for path, raw in changes.items():
        path.write_bytes(raw)
        if path.read_bytes() != raw:
            raise RuntimeError("Snooze installation read-back mismatch")


@contextmanager
def baseline(package):
    """Reconstruct verified .18 inputs for the older native provenance tests."""
    originals = {name: transform(name, (package / name).read_bytes(), reverse=True)
                 for name in FILES}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for overlay in ("stream_state", "alexa_handoff"):
            manifest = json.loads((ROOT / overlay / "manifest.json").read_text())
            for name in set(manifest["files"]) | set(manifest["preserve"]):
                path = root / name
                if not path.resolve().is_relative_to(root):
                    raise ValueError("Invalid provenance path")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(originals[name] if name in originals else (package / name).read_bytes())
        yield root


if __name__ == "__main__":
    install(Path(importlib.util.find_spec("music_assistant").origin).parent)

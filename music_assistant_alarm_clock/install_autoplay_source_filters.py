"""Install the audited Autoplay filter overlay at image build time."""
import hashlib
import importlib.util
import json
from pathlib import Path


SOURCE_COMMIT = "f6b0cce7f3e0288f96f34164c5739f691f0d5aa8"
FILES = {
    "autoplay.py": (
        "849a1de9c09d5a144e00cfaf48c6652dd777ad33f0026f608efafbb79956b947",
        "815f0905d8d7e3c5321bc21c4430a17ea280c0efdd186a79216d8139c37a940c",
    ),
    "config.py": (
        "6298e9412f3f7135ed4087dacf5c1d0bac1fabdc90bdefa451d9740352ea2bd0",
        "662e30848e4d4b983551faec0375ba231b43e7571d423bede15ee4439fa7fcfd",
    ),
    "queue_loader.py": (
        "6736d4307a0aa2a368229214e651fbfc8e5af1f900f4baff7ab79d4fd0e73142",
        "26575b4a6fce74435747d24992204e9027bb797bbea8a5740db831439443c8ba",
    ),
    "strings.json": (
        "55d8c8bd796008d155144448ddbcdb44778fc4ef0404127fd5ce52e2f39b27f2",
        "eeef90f88090dfd9ea3966729440524f7101aa789d2e58ae7cc3b2e9bddade7e",
    ),
    "autoplay_filters.py": (
        None, "d174892b61768051cc9179fd73135bb5d30a35c2f66ba774f01443772e6bcbc3",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def install(src, target):
    writes = {}
    for name, (expected_before, expected_after) in FILES.items():
        original = target / name
        candidate = (src / name).read_bytes()
        before = sha(original.read_bytes()) if original.is_file() else None
        if before != expected_before or sha(candidate) != expected_after:
            raise RuntimeError(f"Autoplay overlay checksum mismatch: {name}")
        if name.endswith(".py"):
            compile(candidate, name, "exec")
        else:
            json.loads(candidate)
        writes[original] = candidate
    for path, data in writes.items():
        path.write_bytes(data)


if __name__ == "__main__":
    spec = importlib.util.find_spec("music_assistant")
    if not spec or not spec.origin:
        raise RuntimeError("Cannot find the Music Assistant server package")
    install(Path(__file__).with_name("autoplay_source_overlay"),
            Path(spec.origin).parent / "controllers" / "player_queues")
    from music_assistant.controllers.player_queues.autoplay import Autoplay
    from music_assistant.controllers.player_queues.config import _autoplay_source_filter_entries
    if not hasattr(Autoplay, "seasonal_source_tracks") or len(_autoplay_source_filter_entries()) != 8:
        raise RuntimeError("Autoplay filter build probe failed")
    print(f"Installed and imported scoped Autoplay filters from {SOURCE_COMMIT}")

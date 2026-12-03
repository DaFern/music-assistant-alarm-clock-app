"""Hash-guarded build-time source overlay; never a service-start hook."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

# The preparation tool replaces this marker with the reviewed, embedded contract.
CONTRACT = {'component': 'addon', 'roots': 1, 'before': {'providers/alexa/__init__.py': '31536c9d16ed97755ece5ddebc84c924902695a34c9eb86ad10b37770cf10b82', 'controllers/player_queues/playback_tracker.py': 'a94421852914ae82c055bc2924ae5f0ae004388842ebfdbeb9f6ff2d81b1b837'}, 'after': {'providers/alexa/__init__.py': '1f96f50a8f1b7b1e07121c466dd12552186fab54aca6bac12a6b1eec6ac64abd', 'controllers/player_queues/playback_tracker.py': '001f7b9eea4c547e792f7add12e198959223c73ed7eed04ac1a04fc69193ea76', 'providers/alexa/echo_state.py': '9e917a23be12ef48821895b9f04acf6a969c36ec02f0708be33d6e0972fb3e2f'}, 'preserve': {'controllers/player_queues/alexa_recovery_timeline.py': '2edf730f62096922a8275c29f139499a82ded025b07cfa64bab06be7ba8a6b4d', 'controllers/player_queues/audiobook_metadata.py': '86f1a15d320ca71884b1df7ea27bd9fb82cc82f866ab67968047c1617c5552d9', 'controllers/player_queues/chapter_control.py': 'e34621bf3a8121faac06f845dc97bad0a93e940ec028387dc2584f32c6a78b1d', 'controllers/player_queues/chapter_navigation.py': '4a95516a9593a8e603f8127284586dfb3027b312920cc1a67d7446b1a56b253d', 'controllers/player_queues/controller.py': '785e49899d951053025e61f8a1cc9d51e2252ce95c2bfb6b2f5468e1b58841ff', 'controllers/player_queues/helpers.py': 'a7dbeb91a770d14b61a38b54d3504bbe48aa6fa9f89a5d1feeb6fd81120c5f7f', 'controllers/player_queues/media_resolver.py': '5ccce3ce37a644ee665ff3c96a049f1669a5eeaac09a64a4effe75cd72c96687', 'controllers/streams/audio.py': '4afc1d8f3965dd613de599ae1f1748700395e374a9a2714bff7b4f4bf0097dbb'}}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_path(root, name, *, missing=False):
    root = Path(root)
    path = root / name
    if root.is_symlink():
        raise RuntimeError("Linked package root refused")
    for parent in [path, *path.parents]:
        if parent == root.parent:
            break
        if parent.is_symlink():
            raise RuntimeError("Linked overlay path refused: " + name)
    if missing:
        if path.exists():
            raise RuntimeError("New module already exists: " + name)
    elif not path.is_file():
        raise RuntimeError("Missing source: " + name)
    return path


def install(roots, overlay):
    """Preflight every input and candidate before writing any image source."""
    contract = CONTRACT
    manifest_path = checked_path(overlay, "manifest.json")
    if json.loads(manifest_path.read_text()) != contract:
        raise RuntimeError("Overlay manifest disagrees with embedded build contract")
    if len(roots) != contract["roots"]:
        raise RuntimeError("Unexpected number of image source roots")
    candidates = {}
    for name, expected in contract["after"].items():
        raw = checked_path(overlay, name).read_bytes()
        if digest(raw) != expected:
            raise RuntimeError("Candidate hash mismatch: " + name)
        compile(raw, name, "exec", dont_inherit=True)
        candidates[name] = raw
    for root in roots:
        for name, expected in {**contract["before"], **contract["preserve"]}.items():
            if digest(checked_path(root, name).read_bytes()) != expected:
                raise RuntimeError("Baseline source changed: " + name)
        for name in contract["after"].keys() - contract["before"].keys():
            checked_path(root, name, missing=True)
    # Only runs during an image build or in a temporary offline test tree.
    for root in roots:
        for name, raw in candidates.items():
            (Path(root) / name).write_bytes(raw)
    for root in roots:
        for name, expected in {**contract["after"], **contract["preserve"]}.items():
            if digest(checked_path(root, name).read_bytes()) != expected:
                raise RuntimeError("Installed source verification failed: " + name)
    return dict(contract["after"])


def main():
    if CONTRACT["component"] == "skill":
        roots = [Path("/app/src"), Path("/app/app")]
    else:
        spec = importlib.util.find_spec("music_assistant")
        if spec is None or spec.origin is None:
            raise RuntimeError("Music Assistant package unavailable")
        roots = [Path(spec.origin).parent]
    result = install(roots, Path(__file__).with_name("verified_stop"))
    print(json.dumps({"installed_source_sha256": result}, sort_keys=True))


if __name__ == "__main__":
    main()

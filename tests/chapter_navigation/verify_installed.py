"""Read installed code/package metadata inside the isolated candidate CI image."""

import hashlib
import importlib.metadata
import inspect
import json
from pathlib import Path
import runpy
import sys

from music_assistant.controllers.player_queues.controller import PlayerQueuesController


def main():
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "music_assistant_alarm_clock/chapter_navigation/manifest.json").read_text())
    # Chapter files remain exact; the controller has the guarded .9 lost-flow
    # and .10 alarm updates layered after chapter installation.
    update = runpy.run_path(str(
        root / "music_assistant_alarm_clock/install_sleep_aware_replay.py"))
    expected = {**manifest["files"], "controller.py": update["AFTER"]}
    profile = json.loads((
        root / "music_assistant_alarm_clock/playback_profile.json"
    ).read_text())["files"]
    for name in tuple(expected):
        record = profile.get("controllers/player_queues/" + name)
        if record is not None:
            if record["before"] != expected[name]:
                raise RuntimeError(f"Playback overlay does not preserve the chapter input: {name}")
            expected[name] = record["after"]
    stream = runpy.run_path(str(root / "music_assistant_alarm_clock/stream_state/provenance.py"))
    snooze = runpy.run_path(str(root / "music_assistant_alarm_clock/install_guarded_snooze.py"))
    for name, digest in tuple(expected.items()):
        module = "controllers/player_queues/" + name
        expected[name] = snooze["expected_digest"](module, stream["expected_digest"](module, digest))
    package = Path(inspect.getfile(PlayerQueuesController)).parent
    actual = {name: hashlib.sha256((package / name).read_bytes()).hexdigest() for name in expected}
    if actual != expected:
        raise RuntimeError("Actual candidate image source differs from reviewed chapter overlay")
    versions = {}
    for name in ("music-assistant-models", "aiohttp", "mashumaro", "shortuuid", "orjson"):
        versions[name] = importlib.metadata.version(name)
    assert callable(PlayerQueuesController.chapter_prepare)
    assert callable(PlayerQueuesController.chapter_compare_and_seek)
    print(json.dumps({"evidence": "isolated built image, not live HA container",
                      "python": sys.version, "files": actual, "dependencies": versions,
                      "guarded_baseline": manifest["baseline"],
                      "baseline_source": manifest["baseline_source"]},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

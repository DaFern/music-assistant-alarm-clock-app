"""Read installed code/package metadata inside the isolated candidate CI image."""

import hashlib
import importlib.metadata
import inspect
import json
from pathlib import Path
import sys

from music_assistant.controllers.player_queues.controller import PlayerQueuesController


def main():
    root = Path(__file__).resolve().parents[2]
    expected = json.loads((root / "music_assistant_alarm_clock/chapter_navigation/manifest.json").read_text())["files"]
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
                      "python": sys.version, "files": actual, "dependencies": versions},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

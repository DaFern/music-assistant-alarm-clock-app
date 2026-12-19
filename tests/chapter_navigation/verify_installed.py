"""Read installed code/package metadata inside the isolated candidate CI image."""

import importlib.metadata
import json
from pathlib import Path
import sys

from music_assistant.controllers.player_queues.controller import PlayerQueuesController


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release211 import MANIFEST, verify_installed


def main(prefix=Path("/opt")):
    actual = verify_installed(prefix / "alarmclock/manifest.json")
    versions = {}
    for name in ("music-assistant-models", "aiohttp", "mashumaro", "shortuuid", "orjson"):
        versions[name] = importlib.metadata.version(name)
    assert callable(PlayerQueuesController.chapter_prepare)
    assert callable(PlayerQueuesController.chapter_compare_and_seek)
    print(json.dumps({"evidence": "installed package audit",
                      "python": sys.version, "files": actual, "dependencies": versions,
                      "guarded_baseline": MANIFEST["base"],
                      "baseline_source": MANIFEST["server"]},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

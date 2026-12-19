"""Verify exact installed server modules and every frontend asset in a native CI image."""

import hashlib
import importlib.metadata
import inspect
import json
from pathlib import Path
import sys

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant_models.player_queue import PlayerQueue


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release211 import MANIFEST, RECIPE, verify_installed


def main(prefix=Path("/opt")):
    actual = verify_installed(prefix / "alarmclock/manifest.json")
    frontend = json.loads((RECIPE / "frontend.json").read_text())
    proof = json.loads((prefix / "playback-profile/BUILD_PROOF.json").read_text())
    for field, expected in frontend.items():
        if proof[field] != expected:
            raise RuntimeError(f"Installed frontend provenance mismatch: {field}")
    if not proof["tests"]["success"] or not proof["tests"]["numPassedTests"] or proof["tests"]["numFailedTests"]:
        raise RuntimeError("Missing successful frontend tests")
    expected_version = frontend["frontend_version"]
    if importlib.metadata.version("music-assistant-frontend") != expected_version:
        raise RuntimeError("The patched frontend is not installed")
    distribution = importlib.metadata.distribution("music-assistant-frontend")
    site = Path(distribution.locate_file(""))
    for name, expected in proof["package_files"].items():
        if hashlib.sha256((site / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Installed frontend asset mismatch: {name}")
    files = {
        path.relative_to(site).as_posix()
        for path in (site / "music_assistant_frontend").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    if files != set(proof["package_files"]):
        raise RuntimeError("Frontend contains missing or stale assets")
    scripts = [
        (site / name).read_bytes() for name in files if name.endswith(".js")
    ]
    if not any(b"player_queues/playback_profile" in raw for raw in scripts):
        raise RuntimeError("Frontend has no authorized playback-profile read")
    if not any(b"Library:" in raw for raw in scripts):
        raise RuntimeError("Frontend library label is missing")
    for marker in (b"[playback-library]", b"data-library-diagnostic", b"lookup_failed", b"invalid_response"):
        if not any(marker in raw for raw in scripts):
            raise RuntimeError(f"Installed diagnostic marker is missing: {marker.decode()}")
    assert callable(PlayerQueuesController.get_playback_profile)
    assert "Scope.QUEUES_READ" in inspect.getsource(PlayerQueuesController.get_playback_profile)
    assert "userid" not in PlayerQueue.__dataclass_fields__
    assert "playback_profile_known" not in PlayerQueue.__dataclass_fields__
    print(json.dumps({
        "evidence": "installed package audit",
        "python": sys.version,
        "server_source_commit": MANIFEST["server"],
        "server_patch_sha256": MANIFEST["patch_sha256"],
        "server_files": actual,
        "frontend_version": expected_version,
        "frontend_source_commit": proof["source_commit"],
        "frontend_patch_sha256": proof["patch_sha256"],
        "frontend_wheel_sha256": proof["wheel_sha256"],
        "frontend_file_count": len(files),
        "frontend_tests": proof.get("tests"),
    }, indent=2))


if __name__ == "__main__":
    main()

"""Verify exact installed server modules and every frontend asset in a native CI image."""

import hashlib
import importlib.metadata
import importlib.util
import inspect
import json
import os
from pathlib import Path
import runpy
import sys

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant_models.player_queue import PlayerQueue


def main():
    root = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
    manifest = json.loads((root / "playback_profile.json").read_text())
    package = Path(importlib.util.find_spec("music_assistant").origin).parent
    stream = runpy.run_path(str(root / "stream_state/provenance.py"))
    handoff = runpy.run_path(str(root / "alexa_handoff/provenance.py"))
    snooze = runpy.run_path(str(root / "install_guarded_snooze.py"))
    with snooze["baseline"](package) as previous:
        stream_proof = stream["verify_build_proof"](previous, Path("/opt/stream-state/BUILD_PROOF.json"))
        handoff_proof = handoff["verify_build_proof"](previous, Path("/opt/alexa-handoff/BUILD_PROOF.json"))

    def final_digest(name, digest):
        return snooze["expected_digest"](name, handoff["expected_digest"](name, stream["expected_digest"](name, digest)))
    actual = {}
    for name, record in manifest["files"].items():
        actual[name] = hashlib.sha256((package / name).read_bytes()).hexdigest()
        if actual[name] != final_digest(name, record["after"]):
            raise RuntimeError(f"Installed playback module mismatch: {name}")
    announcement = json.loads((root / "announcement_state/manifest.json").read_text())
    announcement_proof = json.loads(Path("/opt/announcement-state/BUILD_PROOF.json").read_text())
    expected_announcement = {name: record["after"] for name, record in announcement["files"].items()}
    if (
        announcement_proof["patch_sha256"] != announcement["patch_sha256"]
        or announcement_proof["files"] != expected_announcement
        or announcement_proof["preserved"] != announcement["preserve"]
    ):
        raise RuntimeError("Installed announcement-state provenance mismatch")
    for name, digest in {**expected_announcement, **announcement["preserve"]}.items():
        if hashlib.sha256((package / name).read_bytes()).hexdigest() != final_digest(name, digest):
            raise RuntimeError(f"Installed announcement-state module mismatch: {name}")
    frontend_root = root / "playback_profile_frontend"
    frontend = json.loads((frontend_root / "manifest.json").read_text())
    diagnostic = json.loads((frontend_root / "diagnostics.json").read_text())
    readiness = json.loads((frontend_root / "readiness.json").read_text())
    proof = json.loads(Path("/opt/playback-profile/BUILD_PROOF.json").read_text())
    for field in ("source_commit", "patch_sha256", "wheel"):
        expected = readiness["wheel"] if field == "wheel" else frontend[field]
        if proof[field] != expected:
            raise RuntimeError(f"Installed frontend provenance mismatch: {field}")
    if proof.get("diagnostics_patch_sha256") != diagnostic["patch_sha256"]:
        raise RuntimeError("Installed diagnostic patch provenance mismatch")
    if proof.get("readiness_patch_sha256") != readiness["patch_sha256"]:
        raise RuntimeError("Installed readiness patch provenance mismatch")
    if os.environ.get("PLAYBACK_PROFILE_NATIVE_PROOF") == "1":
        if not proof["tests_requested"] or not proof["tests"]["success"]:
            raise RuntimeError("Native CI image was built without successful frontend tests")
    expected_version = readiness["frontend_version"]
    if proof.get("frontend_version") != expected_version:
        raise RuntimeError("Installed frontend version provenance mismatch")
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
        "evidence": "isolated native image, not live playback acceptance",
        "python": sys.version,
        "server_source_commit": manifest["source_commit"],
        "server_files": actual,
        "announcement_state_patch_sha256": announcement["patch_sha256"],
        "announcement_state_files": expected_announcement,
        "stream_state": stream_proof,
        "alexa_handoff": handoff_proof,
        "frontend_version": expected_version,
        "frontend_source_commit": proof["source_commit"],
        "frontend_patch_sha256": proof["patch_sha256"],
        "diagnostics_patch_sha256": proof["diagnostics_patch_sha256"],
        "readiness_patch_sha256": proof["readiness_patch_sha256"],
        "frontend_wheel_sha256": proof["wheel_sha256"],
        "frontend_file_count": len(files),
        "frontend_tests": proof.get("tests"),
        "build_node": proof["node"],
        "build_pnpm": proof["pnpm"],
    }, indent=2))


if __name__ == "__main__":
    main()

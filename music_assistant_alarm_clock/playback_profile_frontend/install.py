"""Install only the verified local frontend wheel, without resolving runtime dependencies."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent


def versions() -> dict[str, str]:
    """Snapshot installed runtime distributions except the intentionally replaced frontend."""
    return {
        distribution.metadata["Name"].lower().replace("_", "-"): distribution.version
        for distribution in importlib.metadata.distributions()
        if distribution.metadata["Name"].lower().replace("_", "-") != "music-assistant-frontend"
    }


def main() -> None:
    """Verify provenance and replace the frontend in the disposable image build only."""
    manifest = json.loads((ROOT / "manifest.json").read_text())
    proof = json.loads((ROOT / "BUILD_PROOF.json").read_text())
    for field in (
        "source_commit", "patch_sha256", "wheel", "diagnostics_patch_sha256",
        "readiness_patch_sha256", "frontend_version",
    ):
        if proof.get(field) != manifest.get(field):
            raise RuntimeError(f"Frontend provenance mismatch: {field}")
    wheel = ROOT / manifest["wheel"]
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != proof["wheel_sha256"]:
        raise RuntimeError("Frontend wheel checksum mismatch")
    if importlib.metadata.version("music-assistant-frontend") != manifest["source_tag"]:
        raise RuntimeError("Unexpected original frontend; refusing an unreviewed replacement")
    before = versions()
    with zipfile.ZipFile(wheel) as archive:
        metadata = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        if len(metadata) != 1:
            raise RuntimeError("Invalid frontend wheel metadata")
        expected_version = next(
            line.removeprefix("Version: ").strip()
            for line in archive.read(metadata[0]).decode().splitlines()
            if line.startswith("Version: ")
        )
    if manifest.get("frontend_version", expected_version) != expected_version:
        raise RuntimeError("Frontend wheel version does not match the reviewed manifest")
    subprocess.run(
        [str(ROOT / "uv"), "--no-cache", "pip", "install", "--python", sys.executable,
         "--no-index", "--no-deps", "--reinstall", str(wheel)],
        check=True,
    )
    if importlib.metadata.version("music-assistant-frontend") != expected_version:
        raise RuntimeError("Frontend installation did not activate the expected version")
    if versions() != before:
        raise RuntimeError("Installing the frontend changed unrelated runtime distributions")
    installed = Path(importlib.metadata.distribution("music-assistant-frontend").locate_file(""))
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.startswith("music_assistant_frontend/") and not name.endswith("/"):
                if (installed / name).read_bytes() != archive.read(name):
                    raise RuntimeError(f"Installed frontend asset mismatch: {name}")
    print(json.dumps({
        "frontend_version": expected_version, "wheel_sha256": proof["wheel_sha256"],
        "source_commit": proof["source_commit"], "patch_sha256": proof["patch_sha256"],
        "readiness_patch_sha256": proof.get("readiness_patch_sha256"),
        "other_runtime_distributions_unchanged": True,
    }), flush=True)


if __name__ == "__main__":
    main()

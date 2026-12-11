"""Prepare the guarded .15 readiness layer in disposable .14 frontend sources."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path(__file__).resolve().parent
FILES = {
    "src/composables/playbackLibrary.ts",
    "tests/composables/playbackLibrary.test.ts",
    "tests/composables/playbackLibraryTransport.test.ts",
    "tests/layouts/PlayerTrackDetails.test.ts",
    "pyproject.toml",
}


def sha(path: Path) -> str:
    """Return a file checksum."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_recipe(root: Path = ROOT) -> tuple[dict, dict, dict]:
    """Require the frozen .14 recipe and restrict edits to readiness/tests."""
    readiness = json.loads((root / "readiness.json").read_text())
    for name, field in (
        ("diagnostics.json", "base_diagnostics_sha256"),
        ("readiness.patch", "patch_sha256"),
    ):
        if sha(root / name) != readiness[field]:
            raise ValueError(f"Readiness recipe checksum mismatch: {name}")
    baseline = runpy.run_path(str(root / "prepare_diagnostics.py"))["load_recipe"](root)[2]
    if set(readiness["files"]) != FILES:
        raise ValueError("Readiness edits must stay in the label, tests and wheel version")
    candidate = deepcopy(baseline)
    for name, record in readiness["files"].items():
        expected = baseline["files"].get(name, {}).get("after", baseline["source_files"].get(name))
        if record["before"] != expected:
            raise ValueError(f"Readiness patch is not based on .14: {name}")
        candidate["files"][name] = record
    candidate["wheel"] = readiness["wheel"]
    candidate["frontend_version"] = readiness["frontend_version"]
    candidate["readiness_patch_sha256"] = readiness["patch_sha256"]
    return baseline, readiness, candidate


def main() -> None:
    """Check/apply readiness; the frozen .13/.14 layers remain unchanged."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT or ROOT in source.parents or not (source / "src").is_dir():
        parser.error("Use separate disposable frontend sources")
    baseline, readiness, candidate = load_recipe()
    verify = runpy.run_path(str(ROOT / "build.py"))["verify"]
    if args.verify_only:
        verify(source, candidate, "after")
    else:
        verify(source, baseline, "after")
        patch = str(ROOT / "readiness.patch")
        subprocess.run(["git", "apply", "--check", patch], cwd=source, check=True)
        if args.apply:
            subprocess.run(["git", "apply", patch], cwd=source, check=True)
            verify(source, candidate, "after")
    print(json.dumps({
        "scope": readiness["scope"],
        "patch_sha256": readiness["patch_sha256"],
        "files": sorted(readiness["files"]),
        "applied": args.apply,
        "verified_candidate": args.apply or args.verify_only,
    }, indent=2))


if __name__ == "__main__":
    main()

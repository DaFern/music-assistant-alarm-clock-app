"""Replay the reviewed .14 diagnostic layer in disposable .13 frontend sources only."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import runpy
import subprocess

ROOT = Path(__file__).resolve().parent


def sha(path: Path) -> str:
    """Return a file checksum."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_recipe(root: Path = ROOT) -> tuple[dict, dict, dict]:
    """Require the exact .13 source recipe and reviewed builder before diagnostics."""
    base = json.loads((root / "manifest.json").read_text())
    diagnostic = json.loads((root / "diagnostics.json").read_text())
    for name, field in (
        ("manifest.json", "base_manifest_sha256"),
        ("build.py", "base_build_sha256"),
        ("playback-profile.patch", "base_patch_sha256"),
        ("diagnostics.patch", "patch_sha256"),
    ):
        if sha(root / name) != diagnostic[field]:
            raise ValueError(f"Diagnostic recipe checksum mismatch: {name}")
    candidate = deepcopy(base)
    for name, record in diagnostic["files"].items():
        path = PurePosixPath(name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or (path.parts[0] not in ("src", "tests") and name != "pyproject.toml")
        ):
            raise ValueError("Diagnostic edits must stay in frontend source/tests")
        expected = base["files"].get(name, {}).get("after", base["source_files"].get(name))
        if record["before"] != expected:
            raise ValueError(f"Diagnostic patch is not based on .13: {name}")
        candidate["files"][name] = record
    candidate["wheel"] = diagnostic["wheel"]
    candidate["frontend_version"] = diagnostic["frontend_version"]
    candidate["diagnostics_patch_sha256"] = diagnostic["patch_sha256"]
    return base, diagnostic, candidate


def main() -> None:
    """Check or apply diagnostics without changing release inputs or building a wheel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT or ROOT in source.parents or not (source / "src").is_dir():
        parser.error("Use separate disposable frontend sources")
    base, diagnostic, candidate = load_recipe()
    verify = runpy.run_path(str(ROOT / "build.py"))["verify"]
    if args.verify_only:
        verify(source, candidate, "after")
    else:
        verify(source, base, "after")
        for name, record in diagnostic["files"].items():
            path = source / name
            if path.is_symlink():
                raise ValueError(f"Diagnostic source must not be symlinked: {name}")
            actual = sha(path) if path.exists() else None
            if actual != record["before"]:
                raise ValueError(f"Diagnostic input mismatch: {name}")
        patch = str(ROOT / "diagnostics.patch")
        subprocess.run(["git", "apply", "--check", patch], cwd=source, check=True)
        if args.apply:
            subprocess.run(["git", "apply", patch], cwd=source, check=True)
            verify(source, candidate, "after")
    print(json.dumps({
        "scope": "reviewed .14 diagnostic layer; no runtime state changes",
        "patch_sha256": diagnostic["patch_sha256"],
        "files": sorted(diagnostic["files"]),
        "applied": args.apply,
        "verified_candidate": args.apply or args.verify_only,
    }, indent=2))


if __name__ == "__main__":
    main()

"""Verify/apply the pinned frontend patch and build a local candidate, never publish it."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent


def verify(source: Path, manifest: dict, state: str) -> None:
    """Refuse stale, partially patched or mismatched build inputs."""
    for name, original in manifest["source_files"].items():
        expected = manifest["files"].get(name, {}).get(state, original)
        path = source / name
        if path.is_symlink():
            raise ValueError(f"Source must not contain symlinked build inputs: {name}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if actual != expected:
            raise ValueError(f"Pinned source mismatch: {name}")
    permitted = set(manifest["source_files"]) | set(manifest["files"])
    for directory in ("src", "public", "tests"):
        for path in (source / directory).rglob("*"):
            if path.is_file() and path.relative_to(source).as_posix() not in permitted:
                raise ValueError(f"Unexpected source file: {path.relative_to(source)}")
    for name, hashes in manifest["files"].items():
        path = source / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if actual != hashes[state]:
            raise ValueError(f"{state} input mismatch: {name}")
    for name, expected in manifest["build_inputs"].items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen build input mismatch: {name}")


def main() -> None:
    """Build only in an explicitly supplied disposable frontend source tree."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--apply", action="store_true", help="Apply to a fresh pinned source tree")
    parser.add_argument("--build", action="store_true", help="Type-check, bundle and build a wheel")
    parser.add_argument("--test", action="store_true", help="Run the full pinned frontend test suite")
    parser.add_argument("--diagnostics", action="store_true", help="Include the reviewed .14 diagnostic layer")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT or ROOT in source.parents or not (source / "src").is_dir():
        parser.error("Use a separate disposable upstream frontend source tree")
    manifest = json.loads((ROOT / "manifest.json").read_text())
    baseline = manifest
    if args.diagnostics:
        manifest = runpy.run_path(str(ROOT / "prepare_diagnostics.py"))["load_recipe"]()[2]
    patch = ROOT / "playback-profile.patch"
    if hashlib.sha256(patch.read_bytes()).hexdigest() != manifest["patch_sha256"]:
        raise ValueError("Frontend patch checksum mismatch")
    if args.apply:
        verify(source, baseline, "before")
        subprocess.run(["git", "apply", "--check", str(patch)], cwd=source, check=True)
        subprocess.run(["git", "apply", str(patch)], cwd=source, check=True)
        if args.diagnostics:
            subprocess.run(
                [sys.executable, str(ROOT / "prepare_diagnostics.py"), str(source), "--apply"],
                check=True,
            )
    verify(source, manifest, "after")
    print(f"Verified frontend {manifest['source_commit']} + {manifest['patch_sha256']}", flush=True)
    env = {**os.environ, "NODE_OPTIONS": "--max-old-space-size=3072"}
    pnpm = ["npm", "exec", "--yes", "--package=pnpm@11.8.0", "--", "pnpm"]
    if args.build or args.test:
        subprocess.run(
            pnpm + ["install", "--frozen-lockfile", "--ignore-scripts"], cwd=source, env=env, check=True
        )
    if args.test:
        test_args = pnpm + ["exec", "vitest", "run", "--maxWorkers=1"]
        if args.output:
            args.output.resolve().mkdir(parents=True, exist_ok=True)
            test_args += [
                "--reporter=json",
                "--outputFile=" + str(args.output.resolve() / "FRONTEND_TEST_RESULTS.json"),
            ]
        subprocess.run(
            test_args, cwd=source, env=env, check=True
        )
    if args.build:
        if args.output is None:
            parser.error("--build requires --output for local artifacts")
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=True)
        subprocess.run(pnpm + ["build"], cwd=source, env=env, check=True)
        verify(source, manifest, "after")
        subprocess.run(
            [sys.executable, "-c",
             "from setuptools.build_meta import build_wheel; import sys; build_wheel(sys.argv[1])",
             str(output)],
            cwd=source, env=env, check=True,
        )
        wheel = output / manifest["wheel"]
        proof = {
            "source_commit": manifest["source_commit"],
            "patch_sha256": manifest["patch_sha256"],
            "wheel": wheel.name,
            "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
            "node": subprocess.check_output(["node", "--version"], text=True).strip(),
            "pnpm": "11.8.0",
            "python": sys.version.split()[0],
            "setuptools": importlib.metadata.version("setuptools"),
            "tests_requested": args.test,
        }
        if args.diagnostics:
            proof["diagnostics_patch_sha256"] = manifest["diagnostics_patch_sha256"]
            proof["frontend_version"] = manifest["frontend_version"]
        with zipfile.ZipFile(wheel) as archive:
            proof["package_files"] = {
                name: hashlib.sha256(archive.read(name)).hexdigest()
                for name in archive.namelist()
                if name.startswith("music_assistant_frontend/") and not name.endswith("/")
            }
        if args.test:
            result = json.loads((output / "FRONTEND_TEST_RESULTS.json").read_text())
            if not result["success"] or result["numFailedTests"]:
                raise ValueError("Frontend tests did not pass")
            proof["tests"] = {
                key: result[key]
                for key in ("success", "numTotalTests", "numPassedTests", "numFailedTests")
            }
        (output / "BUILD_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n")
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()

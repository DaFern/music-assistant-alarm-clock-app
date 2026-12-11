"""Build the .15 readiness wheel on the frozen .13/.14 recipes, never deploy it."""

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


def main() -> None:
    """Replay all guarded layers and build only in a disposable source directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT or ROOT in source.parents or not (source / "src").is_dir():
        parser.error("Use separate disposable frontend sources")
    if args.build and args.output is None:
        parser.error("--build requires --output for local artifacts")
    _, readiness, manifest = runpy.run_path(str(ROOT / "prepare_readiness.py"))["load_recipe"]()
    verify = runpy.run_path(str(ROOT / "build.py"))["verify"]
    if args.apply:
        subprocess.run(
            [sys.executable, str(ROOT / "build.py"), str(source), "--apply", "--diagnostics"],
            check=True,
        )
        subprocess.run(
            [sys.executable, str(ROOT / "prepare_readiness.py"), str(source), "--apply"],
            check=True,
        )
    verify(source, manifest, "after")
    print(f"Verified .15 frontend + {readiness['patch_sha256']}", flush=True)
    env = {**os.environ, "NODE_OPTIONS": "--max-old-space-size=3072"}
    pnpm = ["npm", "exec", "--yes", "--package=pnpm@11.8.0", "--", "pnpm"]
    if args.build or args.test:
        subprocess.run(
            pnpm + ["install", "--frozen-lockfile", "--ignore-scripts"],
            cwd=source, env=env, check=True,
        )
    if args.test:
        test_args = pnpm + ["exec", "vitest", "run", "--maxWorkers=1"]
        if args.output:
            args.output.resolve().mkdir(parents=True, exist_ok=True)
            test_args += [
                "--reporter=json",
                "--outputFile=" + str(args.output.resolve() / "FRONTEND_TEST_RESULTS.json"),
            ]
        subprocess.run(test_args, cwd=source, env=env, check=True)
    if args.build:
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
            "diagnostics_patch_sha256": manifest["diagnostics_patch_sha256"],
            "readiness_patch_sha256": manifest["readiness_patch_sha256"],
            "frontend_version": manifest["frontend_version"],
            "wheel": wheel.name,
            "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
            "node": subprocess.check_output(["node", "--version"], text=True).strip(),
            "pnpm": "11.8.0",
            "python": sys.version.split()[0],
            "setuptools": importlib.metadata.version("setuptools"),
            "tests_requested": args.test,
        }
        with zipfile.ZipFile(wheel) as archive:
            proof["package_files"] = {
                name: hashlib.sha256(archive.read(name)).hexdigest()
                for name in archive.namelist()
                if name.startswith("music_assistant_frontend/") and not name.endswith("/")
            }
        if args.test:
            result = json.loads((output / "FRONTEND_TEST_RESULTS.json").read_text())
            if not result["success"] or result["numFailedTests"] or result["numPendingTests"]:
                raise ValueError("Frontend tests did not all pass")
            proof["tests"] = {
                key: result[key]
                for key in ("success", "numTotalTests", "numPassedTests", "numFailedTests")
            }
        (output / "BUILD_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n")
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()

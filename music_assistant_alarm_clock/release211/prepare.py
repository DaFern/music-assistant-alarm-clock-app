"""Prepare the release overlays from pinned, verified upstream inputs."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
WHEEL = "music_assistant-2.11.1-py3-none-any.whl"
WHEEL_SHA = "f9a08bfb49d67ad2a90663d50dd126516e85d50c7eda8a2ee0a42bc49be2500e"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_server(output):
    manifest = json.loads((HERE / "manifest.json").read_text())
    if digest(HERE / "server.patch") != manifest["patch_sha256"]:
        raise ValueError("Unexpected server patch")
    files = manifest["files"]
    output.mkdir()
    wheel = output.parent / WHEEL
    with urlopen(f"https://github.com/music-assistant/server/releases/download/2.11.1/{WHEEL}",
                 timeout=120) as response:
        wheel.write_bytes(response.read())
    if digest(wheel) != WHEEL_SHA:
        raise ValueError("Unexpected server wheel")
    with ZipFile(wheel) as archive:
        for name, record in files.items():
            if not name.startswith("music_assistant/") or ".." in Path(name).parts:
                raise ValueError(name)
            if name in archive.namelist():
                archive.extract(name, output)
            path = output / name
            if (digest(path) if path.exists() else None) != record["before"]:
                raise ValueError(f"Unexpected wheel source: {name}")
    subprocess.run(["git", "apply", "--whitespace=error", HERE / "server.patch"],
                   cwd=output, check=True)
    actual = {p.relative_to(output).as_posix(): digest(p)
              for p in output.rglob("*") if p.is_file()}
    if actual != {name: record["after"] for name, record in files.items()}:
        raise ValueError("Patched files differ from the reviewed release manifest")


def prepare_frontend(source):
    spec = json.loads((HERE / "frontend.json").read_text())
    patch = HERE / "frontend.patch"
    if digest(patch) != spec["patch_sha256"]:
        raise ValueError("Unexpected frontend patch")
    subprocess.run(["git", "clone", "--depth", "1", "--branch", spec["source_tag"],
                    "https://github.com/music-assistant/frontend.git", source], check=True)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source,
                               text=True).strip() != spec["source_commit"]:
        raise ValueError("Unexpected frontend source")
    subprocess.run(["git", "apply", "--index", "--whitespace=error", patch],
                   cwd=source, check=True)


def record_build(output, report):
    spec = json.loads((HERE / "frontend.json").read_text())
    tests = json.loads(report.read_text())
    if not tests["success"] or not tests["numPassedTests"] or tests["numFailedTests"]:
        raise ValueError("Missing successful frontend test run")
    wheel = output / spec["wheel"]
    with ZipFile(wheel) as archive:
        assets = {name: hashlib.sha256(archive.read(name)).hexdigest()
                  for name in archive.namelist()
                  if name.startswith("music_assistant_frontend/") and not name.endswith("/")}
    if not assets:
        raise ValueError("Missing frontend assets")
    proof = dict(spec, wheel_sha256=digest(wheel), package_files=assets,
                 tests={key: tests[key] for key in ("success", "numPassedTests", "numFailedTests")})
    (output / "manifest.json").write_bytes((HERE / "frontend.json").read_bytes())
    (output / "BUILD_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n")


if __name__ == "__main__":
    {"server": prepare_server, "frontend": prepare_frontend, "proof": record_build}[
        sys.argv[1]
    ](*(Path(arg).resolve() for arg in sys.argv[2:]))

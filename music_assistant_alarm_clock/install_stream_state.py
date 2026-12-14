"""Install the reviewed .17 stream-state overlay in an isolated Docker build only."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent


def transform(package: Path, recipe: Path | None = None) -> dict[Path, bytes]:
    recipe = recipe or ROOT / "stream_state"
    return runpy.run_path(str(recipe / "prepare.py"))["transform"](package, recipe)


def install(package: Path, destination: Path, recipe: Path | None = None) -> dict:
    """Validate everything before replacing any bytes; record and read back the proof."""
    recipe = recipe or ROOT / "stream_state"
    candidates = transform(package, recipe)
    source = json.loads((recipe / "manifest.json").read_text())
    for path, raw in candidates.items():
        path.write_bytes(raw)
    for path, raw in candidates.items():
        if path.read_bytes() != raw:
            raise RuntimeError(f"Installed stream-state read-back mismatch: {path.name}")
    proof = {
        "base_release": source["base_release"],
        "base_app_commit": source["base_app_commit"],
        "manifest_sha256": hashlib.sha256((recipe / "manifest.json").read_bytes()).hexdigest(),
        "helper_sha256": source["helper_sha256"],
        "files": source["files"],
        "preserved": source["preserve"],
    }
    destination.mkdir(parents=True, exist_ok=True)
    proof_path = destination / "BUILD_PROOF.json"
    proof_path.write_text(json.dumps(proof, indent=2) + "\n")
    provenance = runpy.run_path(str(recipe / "provenance.py"))
    provenance["verify_build_proof"](package, proof_path)
    return proof


def main() -> None:
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    proof = install(Path(spec.origin).parent, Path("/opt/stream-state"))
    print(json.dumps({"stream_state_installed": proof}, sort_keys=True))


if __name__ == "__main__":
    main()

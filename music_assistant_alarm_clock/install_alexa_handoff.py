"""Install the reviewed one-module .18 handoff overlay during an isolated image build."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent


def install(package: Path, destination: Path, recipe: Path | None = None) -> dict:
    recipe = recipe or ROOT / "alexa_handoff"
    preparation = runpy.run_path(str(recipe / "prepare.py"))
    provenance = runpy.run_path(str(recipe / "provenance.py"))
    # Validate all source, preserved modules, exact anchors, syntax and final hash first.
    candidates = preparation["transform"](package, recipe)
    for path, raw in candidates.items():
        path.write_bytes(raw)
        if path.read_bytes() != raw:
            raise RuntimeError("Installed Alexa handoff read-back mismatch")
    proof = provenance["build_proof"]()
    destination.mkdir(parents=True, exist_ok=True)
    proof_path = destination / "BUILD_PROOF.json"
    proof_path.write_text(json.dumps(proof, indent=2) + "\n")
    provenance["verify_build_proof"](package, proof_path)
    return proof


def main() -> None:
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise RuntimeError("Music Assistant package not found")
    proof = install(Path(spec.origin).parent, Path("/opt/alexa-handoff"))
    print(json.dumps({"alexa_handoff_installed": proof}, sort_keys=True))


if __name__ == "__main__":
    main()

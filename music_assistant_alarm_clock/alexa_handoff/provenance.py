"""Exact .18 output/proof checks and checksum-verified .17 recipe fixtures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def manifest() -> dict:
    return json.loads((ROOT / "manifest.json").read_text())


def expected_digest(name: str, previous: str) -> str:
    record = manifest()["files"].get(name)
    if record is None:
        return previous
    if record["before"] != previous:
        raise ValueError(f"Alexa handoff overlay chain mismatch: {name}")
    return record["after"]


def verify_outputs(package: Path) -> dict[str, str]:
    preparation = runpy.run_path(str(ROOT / "prepare.py"))
    source = manifest()
    if set(source["files"]) != {preparation["MODULE"]}:
        raise ValueError("Unexpected Alexa handoff provenance scope")
    if set(source["files"]) & set(source["preserve"]):
        raise ValueError("Overlapping Alexa handoff provenance scope")
    expected = {name: record["after"] for name, record in source["files"].items()}
    expected.update(source["preserve"])
    for name, digest in expected.items():
        if sha(preparation["checked"](package, name).read_bytes()) != digest:
            raise ValueError(f"Installed Alexa handoff module mismatch: {name}")
    return expected


def baseline_sources(package: Path) -> dict[str, bytes]:
    """Reverse only reviewed edits after verifying the complete .18 source set."""
    verify_outputs(package)
    preparation = runpy.run_path(str(ROOT / "prepare.py"))
    source = manifest()
    name = preparation["MODULE"]
    text = (package / name).read_text()
    for old, new in reversed(preparation["EDITS"]):
        if text.count(new) != 1:
            raise ValueError("Reverse Alexa handoff anchor mismatch")
        text = text.replace(new, old, 1)
    raw = text.encode()
    if sha(raw) != source["files"][name]["before"]:
        raise ValueError("Reconstructed .17 player controller mismatch")
    return {name: raw, **{key: (package / key).read_bytes() for key in source["preserve"]}}


def build_proof() -> dict:
    source = manifest()
    return {
        "base_release": source["base_release"],
        "base_app_commit": source["base_app_commit"],
        "manifest_sha256": sha((ROOT / "manifest.json").read_bytes()),
        "files": source["files"],
        "preserved": source["preserve"],
    }


def verify_build_proof(package: Path, proof_path: Path) -> dict:
    expected = verify_outputs(package)
    proof = json.loads(proof_path.read_text())
    if proof != build_proof():
        raise ValueError("Installed Alexa handoff build provenance mismatch")
    return {"proof": proof, "verified_final_modules": expected}

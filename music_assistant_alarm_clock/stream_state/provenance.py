"""Strict cumulative-overlay verification for the isolated .17 image and its tests."""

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
    """Advance a prior exact digest only through the explicitly reviewed overlay."""
    record = manifest()["files"].get(name)
    if record is None:
        return previous
    if record["before"] != previous:
        raise ValueError(f"Stream-state overlay chain mismatch: {name}")
    return record["after"]


def verify_outputs(package: Path) -> dict[str, str]:
    """Require all reviewed final source hashes and every preserved module."""
    preparation = runpy.run_path(str(ROOT / "prepare.py"))
    source = manifest()
    if set(source["files"]) != preparation["FILES"]:
        raise ValueError("Unexpected stream-state provenance scope")
    expected = {name: record["after"] for name, record in source["files"].items()}
    expected.update(source["preserve"])
    for name, digest in expected.items():
        path = preparation["checked"](package, name)
        if sha(path.read_bytes()) != digest:
            raise ValueError(f"Installed stream-state module mismatch: {name}")
    return expected


def baseline_sources(package: Path) -> dict[str, bytes]:
    """Recover only checksum-verified .16 input bytes from the installed .17 tree."""
    verify_outputs(package)
    preparation = runpy.run_path(str(ROOT / "prepare.py"))
    source = manifest()
    result = {}
    for name, record in source["files"].items():
        if record["before"] is None:
            continue
        text = (package / name).read_text()
        for old, new in reversed(preparation["EDITS"][name]):
            if text.count(new) != 1:
                raise ValueError(f"Reverse stream-state anchor mismatch: {name}")
            text = text.replace(new, old, 1)
        raw = text.encode()
        if sha(raw) != record["before"]:
            raise ValueError(f"Reconstructed .16 module mismatch: {name}")
        result[name] = raw
    for name in source["preserve"]:
        result[name] = (package / name).read_bytes()
    return result


def verify_build_proof(package: Path, proof_path: Path) -> dict:
    """Require build provenance as well as the independently checked final source."""
    expected = verify_outputs(package)
    source = manifest()
    proof = json.loads(proof_path.read_text())
    if proof != {
        "base_release": source["base_release"],
        "base_app_commit": source["base_app_commit"],
        "manifest_sha256": sha((ROOT / "manifest.json").read_bytes()),
        "helper_sha256": source["helper_sha256"],
        "files": source["files"],
        "preserved": source["preserve"],
    }:
        raise ValueError("Installed stream-state build provenance mismatch")
    return {"proof": proof, "verified_final_modules": expected}

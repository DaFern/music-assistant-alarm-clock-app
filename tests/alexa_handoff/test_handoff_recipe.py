"""Hash-guarded one-module release; every earlier runtime overlay stays frozen."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
RECIPE = APP / "alexa_handoff"
PREPARE = runpy.run_path(str(RECIPE / "prepare.py"))
PROVENANCE = runpy.run_path(str(RECIPE / "provenance.py"))
INSTALL = runpy.run_path(str(APP / "install_alexa_handoff.py"))
BASE = os.environ.get("MA_HANDOFF_BASELINE")


class HandoffRecipeTests(unittest.TestCase):
    def fixture(self, directory):
        root = Path(directory) / "package"
        root.mkdir()
        manifest = json.loads((RECIPE / "manifest.json").read_text())
        if BASE:
            sources = {name: (Path(BASE) / name).read_bytes()
                       for name in set(manifest["files"]) | set(manifest["preserve"])}
        else:
            spec = importlib.util.find_spec("music_assistant")
            self.assertIsNotNone(spec)
            snooze = runpy.run_path(str(APP / "install_guarded_snooze.py"))
            with snooze["baseline"](Path(spec.origin).parent) as previous:
                sources = PROVENANCE["baseline_sources"](previous)
        for name in set(manifest["files"]) | set(manifest["preserve"]):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(sources[name])
        return root

    def test_scope_frozen_earlier_fixes_and_guarded_release_are_explicit(self):
        manifest = json.loads((RECIPE / "manifest.json").read_text())
        self.assertEqual(set(manifest["files"]), {"controllers/players/controller.py"})
        self.assertEqual(manifest["base_release"], "2.10.14-alarmclock.17")
        self.assertEqual(manifest["base_app_commit"], "b5bbb9ea83f978a5476e07377b96dde8dbb14826")
        for name in (
            "controllers/players/announcements.py", "providers/alexa/echo_state.py",
            "providers/alexa/flow_state.py", "controllers/player_queues/controller.py",
            "controllers/player_queues/playback_profile.py",
        ):
            self.assertIn(name, manifest["preserve"])
        docker = (APP / "Dockerfile").read_text()
        self.assertIn("RUN python -B /tmp/install_alexa_handoff.py", docker)
        self.assertLess(docker.index("RUN python -B /tmp/install_stream_state.py"),
                        docker.index("RUN python -B /tmp/install_alexa_handoff.py"))
        self.assertIn('version: "2.10.14-alarmclock.19"', (APP / "config.yaml").read_text())

    def test_transform_checks_all_inputs_without_writing_and_rejects_duplicate_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            package = self.fixture(directory)
            before = {p: p.read_bytes() for p in package.rglob("*.py")}
            output = PREPARE["transform"](package)
            self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})
            self.assertEqual(len(output), 1)
            for path, raw in output.items():
                self.assertIn(b"ALEXA_PLAYBACK_LOCK_TIMEOUT = 120", raw)
                path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                PREPARE["transform"](package)

    def test_input_or_preserved_drift_never_writes_any_output(self):
        for name in ("controllers/players/controller.py", "providers/alexa/echo_state.py"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                package = self.fixture(directory)
                target = package / name
                target.write_bytes(target.read_bytes() + b"\n# Unreviewed\n")
                before = {p: p.read_bytes() for p in package.rglob("*.py")}
                with self.assertRaises(ValueError):
                    PREPARE["transform"](package)
                self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})

    def test_wrong_output_scope_overlap_and_unsafe_paths_are_rejected(self):
        for mode in ("output", "scope", "overlap", "path"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                package = self.fixture(directory)
                recipe = Path(directory) / "recipe"
                recipe.mkdir()
                source = json.loads((RECIPE / "manifest.json").read_text())
                if mode == "output":
                    source["files"][PREPARE["MODULE"]]["after"] = "0" * 64
                elif mode == "scope":
                    source["files"]["other.py"] = {"before": "0" * 64, "after": "0" * 64}
                elif mode == "overlap":
                    source["preserve"][PREPARE["MODULE"]] = "0" * 64
                else:
                    source["preserve"]["../outside.py"] = "0" * 64
                (recipe / "manifest.json").write_text(json.dumps(source))
                with self.assertRaises(ValueError):
                    PREPARE["transform"](package, recipe)

    def test_source_and_preserved_symlinks_fail_closed(self):
        for name in ("controllers/players/controller.py", "providers/alexa/echo_state.py"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                package = self.fixture(directory)
                target = package / name
                original = Path(directory) / "original.py"
                target.rename(original)
                target.symlink_to(original)
                before = original.read_bytes()
                with self.assertRaisesRegex(ValueError, "Linked"):
                    PREPARE["transform"](package)
                self.assertEqual(original.read_bytes(), before)

    def test_reviewed_output_hash_is_not_a_permissive_old_or_new_allowlist(self):
        source = json.loads((RECIPE / "manifest.json").read_text())
        record = source["files"][PREPARE["MODULE"]]
        self.assertRegex(record["before"], "^[a-f0-9]{64}$")
        self.assertRegex(record["after"], "^[a-f0-9]{64}$")
        self.assertNotEqual(record["before"], record["after"])
        if BASE:
            raw = (Path(BASE) / PREPARE["MODULE"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), record["before"])

    def test_installer_records_exact_proof_and_reconstructs_only_verified_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = self.fixture(directory)
            before = {p.relative_to(package).as_posix(): p.read_bytes()
                      for p in package.rglob("*.py")}
            proof = INSTALL["install"](package, root / "proof")
            verified = PROVENANCE["verify_build_proof"](package, root / "proof/BUILD_PROOF.json")
            self.assertEqual(verified["proof"], proof)
            self.assertEqual(PROVENANCE["baseline_sources"](package), before)
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                INSTALL["install"](package, root / "proof")

    def test_bad_late_preservation_input_leaves_sources_and_proof_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = self.fixture(directory)
            path = package / "providers/plex/setup_flow.py"
            path.write_bytes(path.read_bytes() + b"\n# Unreviewed drift\n")
            before = {p: p.read_bytes() for p in package.rglob("*.py")}
            with self.assertRaises(ValueError):
                INSTALL["install"](package, root / "proof")
            self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})
            self.assertFalse((root / "proof").exists())

    def test_build_proof_source_and_preservation_tampering_are_rejected_independently(self):
        for fault in ("proof", "source", "preserved"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                package = self.fixture(directory)
                INSTALL["install"](package, root / "proof")
                proof = root / "proof/BUILD_PROOF.json"
                if fault == "proof":
                    record = json.loads(proof.read_text())
                    record["manifest_sha256"] = "0" * 64
                    proof.write_text(json.dumps(record))
                else:
                    name = (PREPARE["MODULE"] if fault == "source"
                            else "providers/alexa/echo_state.py")
                    path = package / name
                    path.write_bytes(path.read_bytes() + b"\n# Drift\n")
                with self.assertRaises(ValueError):
                    PROVENANCE["verify_build_proof"](package, proof)
                if fault != "proof":
                    with self.assertRaises(ValueError):
                        PROVENANCE["baseline_sources"](package)

    def test_strict_digest_chain_requires_reviewed_input_not_an_allowlist(self):
        manifest = json.loads((RECIPE / "manifest.json").read_text())
        name = PREPARE["MODULE"]
        record = manifest["files"][name]
        self.assertEqual(PROVENANCE["expected_digest"](name, record["before"]), record["after"])
        for wrong in ("0" * 64, record["after"]):
            with self.assertRaisesRegex(ValueError, "chain mismatch"):
                PROVENANCE["expected_digest"](name, wrong)
        self.assertEqual(PROVENANCE["expected_digest"]("untouched.py", "exact"), "exact")

    def test_native_fixture_uses_verified_installed_bytes_without_host_cache(self):
        spec = importlib.util.find_spec("music_assistant")
        self.assertIsNotNone(spec)
        # The installed candidate is .18 in both local release checks and native CI.
        with tempfile.TemporaryDirectory() as directory, patch.dict(globals(), {"BASE": None}):
            package = self.fixture(directory)
            record = json.loads((RECIPE / "manifest.json").read_text())["files"][PREPARE["MODULE"]]
            self.assertEqual(hashlib.sha256((package / PREPARE["MODULE"]).read_bytes()).hexdigest(),
                             record["before"])


if __name__ == "__main__":
    unittest.main()

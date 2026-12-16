"""Hash/scope guards for a candidate that must never change the existing release."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
ROOT = APP / "stream_state"
PREPARE = runpy.run_path(str(ROOT / "prepare.py"))
PROVENANCE = runpy.run_path(str(ROOT / "provenance.py"))
INSTALL = runpy.run_path(str(APP / "install_stream_state.py"))
BASE = os.environ.get("MA_STREAM_STATE_BASELINE")


class RecipeTests(unittest.TestCase):
    def copy_sources(self, root):
        package = root / "package"
        package.mkdir()
        manifest = json.loads((ROOT / "manifest.json").read_text())
        if BASE:
            sources = {
                name: (Path(BASE) / name).read_bytes()
                for name in set(manifest["files"]) | set(manifest["preserve"])
                if (Path(BASE) / name).exists()
            }
        else:
            spec = importlib.util.find_spec("music_assistant")
            self.assertIsNotNone(spec)
            snooze = runpy.run_path(str(APP / "install_guarded_snooze.py"))
            with snooze["baseline"](Path(spec.origin).parent) as previous:
                sources = PROVENANCE["baseline_sources"](previous)
        for name, raw in sources.items():
            path = package / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        return package

    def test_scope_and_preserved_feedback_guards_are_frozen(self):
        manifest = json.loads((ROOT / "manifest.json").read_text())
        self.assertEqual(set(manifest["files"]), PREPARE["FILES"])
        self.assertEqual(manifest["base_release"], "2.10.14-alarmclock.16")
        self.assertEqual(manifest["preserve"]["providers/alexa/echo_state.py"],
                         "9e917a23be12ef48821895b9f04acf6a969c36ec02f0708be33d6e0972fb3e2f")
        self.assertEqual(manifest["helper_sha256"], hashlib.sha256(
            (ROOT / "flow_state.py").read_bytes()).hexdigest())
        docker = (APP / "Dockerfile").read_text()
        self.assertIn("RUN python -B /tmp/install_stream_state.py", docker)
        self.assertLess(docker.index("RUN python -B /tmp/install_announcement_state.py"),
                        docker.index("RUN python -B /tmp/install_stream_state.py"))
        self.assertIn('version: "2.10.14-alarmclock.19"', (APP / "config.yaml").read_text())

    def test_prepare_preflights_without_writing_or_accepting_a_second_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            package = self.copy_sources(Path(directory))
            before = {p: p.read_bytes() for p in package.rglob("*.py")}
            candidates = PREPARE["transform"](package)
            self.assertEqual(len(candidates), 6)
            self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})
            for path, raw in candidates.items():
                path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "input mismatch"):
                PREPARE["transform"](package)

    def test_modified_inputs_or_preserved_modules_are_rejected_before_writes(self):
        for name in ("providers/alexa/__init__.py", "providers/alexa/echo_state.py"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                package = self.copy_sources(Path(directory))
                target = package / name
                target.write_bytes(target.read_bytes() + b"\n# Unreviewed drift\n")
                before = {p: p.read_bytes() for p in package.rglob("*.py")}
                with self.assertRaises(ValueError):
                    PREPARE["transform"](package)
                self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})

    def test_symlinked_source_and_preexisting_helper_are_rejected(self):
        for mode in ("linked", "helper"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                package = self.copy_sources(Path(directory))
                if mode == "linked":
                    path = package / "providers/alexa/__init__.py"
                    saved = Path(directory) / "original.py"
                    path.rename(saved)
                    path.symlink_to(saved)
                else:
                    (package / "providers/alexa/flow_state.py").write_text("unreviewed = True\n")
                with self.assertRaises(ValueError):
                    PREPARE["transform"](package)

    def test_tampered_helper_scope_output_and_path_are_rejected(self):
        for mode in ("helper", "scope", "output", "path", "overlap"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                package = self.copy_sources(root)
                recipe = root / "recipe"
                recipe.mkdir()
                for name in ("manifest.json", "flow_state.py"):
                    shutil.copy2(ROOT / name, recipe / name)
                manifest = json.loads((recipe / "manifest.json").read_text())
                if mode == "helper":
                    (recipe / "flow_state.py").write_text("unreviewed = True\n")
                elif mode == "scope":
                    manifest["files"]["unreviewed.py"] = {"before": None, "after": "0" * 64}
                elif mode == "output":
                    manifest["files"]["controllers/streams/audio.py"]["after"] = "0" * 64
                elif mode == "path":
                    manifest["preserve"]["../outside.py"] = "0" * 64
                else:
                    manifest["preserve"]["providers/alexa/flow_state.py"] = "0" * 64
                (recipe / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    PREPARE["transform"](package, recipe)

    def test_strict_overlay_chain_does_not_accept_an_unreviewed_previous_hash(self):
        source = json.loads((ROOT / "manifest.json").read_text())
        for name, record in source["files"].items():
            if record["before"] is None:
                continue
            self.assertEqual(PROVENANCE["expected_digest"](name, record["before"]), record["after"])
            with self.assertRaisesRegex(ValueError, "chain mismatch"):
                PROVENANCE["expected_digest"](name, "0" * 64)
        self.assertEqual(PROVENANCE["expected_digest"]("untouched.py", "unchanged"), "unchanged")

    def test_installer_records_and_rechecks_exact_outputs_and_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = self.copy_sources(root)
            before = {p.relative_to(package).as_posix(): p.read_bytes()
                      for p in package.rglob("*.py")}
            proof = INSTALL["install"](package, root / "proof")
            self.assertEqual(proof["files"], json.loads((ROOT / "manifest.json").read_text())["files"])
            verified = PROVENANCE["verify_build_proof"](package, root / "proof/BUILD_PROOF.json")
            self.assertEqual(verified["proof"], proof)
            self.assertEqual(PROVENANCE["baseline_sources"](package), before)
            with self.assertRaisesRegex(ValueError, "input mismatch"):
                INSTALL["install"](package, root / "proof")

    def test_bad_late_installer_input_leaves_every_file_and_proof_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = self.copy_sources(root)
            path = package / "providers/alexa/__init__.py"
            path.write_bytes(path.read_bytes() + b"\n# Drift\n")
            before = {p: p.read_bytes() for p in package.rglob("*.py")}
            with self.assertRaises(ValueError):
                INSTALL["install"](package, root / "proof")
            self.assertFalse((root / "proof").exists())
            self.assertEqual(before, {p: p.read_bytes() for p in package.rglob("*.py")})

    def test_changed_build_proof_and_final_source_are_rejected_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = self.copy_sources(root)
            INSTALL["install"](package, root / "proof")
            proof_path = root / "proof/BUILD_PROOF.json"
            raw = proof_path.read_bytes()
            proof = json.loads(raw)
            proof["helper_sha256"] = "0" * 64
            proof_path.write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError, "build provenance mismatch"):
                PROVENANCE["verify_build_proof"](package, proof_path)
            proof_path.write_bytes(raw)
            path = package / "providers/alexa/flow_state.py"
            path.write_bytes(path.read_bytes() + b"\n# Drift\n")
            with self.assertRaisesRegex(ValueError, "module mismatch"):
                PROVENANCE["verify_build_proof"](package, proof_path)

    def test_native_fixture_recovers_only_verified_dot16_inputs_without_host_cache(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(globals(), {"BASE": None}):
            package = self.copy_sources(Path(directory))
            source = json.loads((ROOT / "manifest.json").read_text())
            for name, record in source["files"].items():
                path = package / name
                if record["before"] is None:
                    self.assertFalse(path.exists())
                else:
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), record["before"])


if __name__ == "__main__":
    unittest.main()

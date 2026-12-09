"""Exact-source, failure-closed and actual installed-image catalogue proofs."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "music_assistant_alarm_clock"
INSTALLER = runpy.run_path(str(APP / "install_catalogue_reconciliation.py"))
MANIFEST = json.loads((APP / "catalogue_reconciliation.json").read_text())


def package_root():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise AssertionError("Actual Music Assistant package required")
    return Path(spec.origin).parent


def original_sources():
    """Recover only the pinned original bytes, independently checking their hashes."""
    result = {}
    for name, record in MANIFEST["files"].items():
        raw = (package_root() / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["after"]:
            raise AssertionError(f"Expected reviewed final module: {name}")
        source = raw.decode()
        for old, new in reversed(record["edits"]):
            if source.count(new) != 1:
                raise AssertionError(f"Reverse source anchor changed: {name}")
            source = source.replace(new, old, 1)
        raw = source.encode()
        if hashlib.sha256(raw).hexdigest() != record["before"]:
            raise AssertionError(f"Original complete hash changed: {name}")
        result[name] = raw
    return result


def populate(root):
    for name, raw in original_sources().items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


class InstallerTests(unittest.TestCase):
    def test_every_full_source_matches_reviewed_commit_and_roundtrips(self):
        for name, raw in original_sources().items():
            with self.subTest(module=name):
                output = INSTALLER["candidate"](raw, MANIFEST["files"][name], name)
                self.assertEqual(output, (package_root() / name).read_bytes())

    def test_changed_input_and_duplicate_install_fail_closed(self):
        for name, raw in original_sources().items():
            record = MANIFEST["files"][name]
            for invalid in (raw + b"\n", (package_root() / name).read_bytes()):
                with self.subTest(module=name), self.assertRaises(RuntimeError):
                    INSTALLER["candidate"](invalid, record, name)

    def test_missing_anchor_and_bad_output_hash_are_rejected(self):
        for name, raw in original_sources().items():
            record = copy.deepcopy(MANIFEST["files"][name])
            record["edits"][0][0] = "not an accepted source anchor"
            with self.subTest(module=name), self.assertRaises(RuntimeError):
                INSTALLER["candidate"](raw, record, name)
            record = copy.deepcopy(MANIFEST["files"][name])
            record["after"] = "0" * 64
            with self.subTest(module=name), self.assertRaises(RuntimeError):
                INSTALLER["candidate"](raw, record, name)

    def test_syntax_is_checked_even_if_output_hash_matches(self):
        raw = b"value = 1\n"
        record = {
            "before": hashlib.sha256(raw).hexdigest(),
            "after": hashlib.sha256(b"this is not valid Python !!!\n").hexdigest(),
            "edits": [["value = 1\n", "this is not valid Python !!!\n"]],
        }
        with self.assertRaises(SyntaxError):
            INSTALLER["candidate"](raw, record, "syntax.py")

    def test_late_bad_module_leaves_all_original_inputs_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            populate(root)
            last = root / list(MANIFEST["files"])[-1]
            last.write_bytes(last.read_bytes() + b"\n")
            before = {name: (root / name).read_bytes() for name in MANIFEST["files"]}
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](root)
            self.assertEqual(
                before, {name: (root / name).read_bytes() for name in MANIFEST["files"]}
            )

    def test_unknown_or_missing_manifest_file_is_rejected(self):
        for name in ("extra.py", "models/music_provider.py"):
            manifest = copy.deepcopy(MANIFEST)
            if name == "extra.py":
                manifest["files"][name] = {}
            else:
                del manifest["files"][name]
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](Path("."), manifest)

    def test_missing_and_symlink_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            populate(root)
            path = root / "models/music_provider.py"
            original = path.read_bytes()
            path.unlink()
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](root)
            external = root / "other.py"
            external.write_bytes(original)
            path.symlink_to(external)
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](root)

    def test_success_preflights_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            populate(root)
            before = original_sources()
            result = INSTALLER["transform"](root)
            self.assertEqual(len(result), 3)
            for name, raw in before.items():
                self.assertEqual((root / name).read_bytes(), raw)
                self.assertEqual(result[root / name], (package_root() / name).read_bytes())


if __name__ == "__main__":
    unittest.main()

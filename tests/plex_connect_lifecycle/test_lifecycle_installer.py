"""Verify final image source and preflight all lifecycle edits before writes."""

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
INSTALLER = runpy.run_path(str(APP / "install_plex_connect_lifecycle.py"))
MANIFEST = json.loads((APP / "plex_connect_lifecycle.json").read_text())


def package():
    spec = importlib.util.find_spec("music_assistant")
    if spec is None or spec.origin is None:
        raise AssertionError("Actual Music Assistant package required")
    return Path(spec.origin).parent


def originals():
    result = {}
    for name, record in MANIFEST["files"].items():
        raw = (package() / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["after"]:
            raise AssertionError("Installed lifecycle source hash changed: " + name)
        text = raw.decode()
        for old, new in reversed(record["edits"]):
            if not new or text.count(new) != 1:
                raise AssertionError("Reverse lifecycle anchor changed: " + name)
            text = text.replace(new, old, 1)
        if hashlib.sha256(text.encode()).hexdigest() != record["before"]:
            raise AssertionError("Pinned lifecycle input hash changed: " + name)
        result[name] = text.encode()
    return result


class InstallerTests(unittest.TestCase):
    def test_full_source_matches_reviewed_commit(self):
        for name, raw in originals().items():
            output = INSTALLER["candidate"](raw, MANIFEST["files"][name], name)
            self.assertEqual(output, (package() / name).read_bytes())

    def test_unknown_input_and_duplicate_install_rejected(self):
        for name, raw in originals().items():
            for invalid in (raw + b"\n", (package() / name).read_bytes()):
                with self.subTest(module=name), self.assertRaises(RuntimeError):
                    INSTALLER["candidate"](invalid, MANIFEST["files"][name], name)

    def test_missing_anchor_and_wrong_output_rejected(self):
        for name, raw in originals().items():
            for key in ("anchor", "hash"):
                record = copy.deepcopy(MANIFEST["files"][name])
                if key == "anchor":
                    record["edits"][0][0] = "not a valid lifecycle anchor"
                else:
                    record["after"] = "0" * 64
                with self.subTest(module=name, guard=key), self.assertRaises(RuntimeError):
                    INSTALLER["candidate"](raw, record, name)

    def test_all_files_preflight_before_any_write(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, raw in originals().items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            final = root / list(MANIFEST["files"])[-1]
            final.write_bytes(final.read_bytes() + b"\n")
            before = {name: (root / name).read_bytes() for name in MANIFEST["files"]}
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](root)
            self.assertEqual(
                before, {name: (root / name).read_bytes() for name in MANIFEST["files"]}
            )

    def test_catalogue_reconciliation_modules_remain_exact_dot11(self):
        catalogue = json.loads((APP / "catalogue_reconciliation.json").read_text())
        for name, record in catalogue["files"].items():
            self.assertEqual(
                hashlib.sha256((package() / name).read_bytes()).hexdigest(), record["after"]
            )

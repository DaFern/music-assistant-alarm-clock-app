"""Installer preflight tests; Docker build separately checks actual .4 inputs."""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "chapter_installer", ROOT / "music_assistant_alarm_clock/install_chapter_navigation.py")
INSTALLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALLER)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / "music_assistant"
        self.target = self.package / "controllers/player_queues"
        self.target.mkdir(parents=True)
        self.overlay = self.root / "overlay"
        self.overlay.mkdir()
        self.original = {
            "controller.py": b"# old controller\n",
            "helpers.py": b"# old helpers\n",
            "media_resolver.py": (
                INSTALLER.RESOLVER_REPLACEMENTS[0][0]
                + "class Resolver:\n"
                + "    async def resolve(self, media_item):\n"
                + "        if True:\n"
                + INSTALLER.RESOLVER_REPLACEMENTS[1][0]
                + "            return media_item\n"
            ).encode(),
        }
        for name, data in self.original.items():
            (self.target / name).write_bytes(data)
        self.files = {name: ("# new " + name + "\n").encode() for name in INSTALLER.FILES}
        self.files["media_resolver.py"] = INSTALLER.resolver_candidate(
            self.original["media_resolver.py"])
        self.manifest = {
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in self.files.items()},
            "baseline": {name: hashlib.sha256(raw).hexdigest()
                         for name, raw in self.original.items()},
        }
        for name, raw in self.files.items():
            if name != "media_resolver.py":
                (self.overlay / name).write_bytes(raw)
        self.save_manifest()
        guard = patch.object(INSTALLER, "ORIGINAL_SHA256", {
            name: hashlib.sha256(raw).hexdigest() for name, raw in self.original.items()})
        guard.start()
        self.addCleanup(guard.stop)

    def save_manifest(self):
        (self.overlay / "manifest.json").write_text(json.dumps(self.manifest))

    def assert_originals_intact(self):
        for name, raw in self.original.items():
            self.assertEqual((self.target / name).read_bytes(), raw)

    def test_good_inputs_install_all_verified_candidates(self):
        result = INSTALLER.install(self.package, self.overlay)
        self.assertEqual(result, self.manifest["files"])
        for name, raw in self.files.items():
            self.assertEqual((self.target / name).read_bytes(), raw)

    def test_changed_original_fails_before_any_writes(self):
        (self.target / "helpers.py").write_bytes(b"changed")
        with self.assertRaises(RuntimeError):
            INSTALLER.install(self.package, self.overlay)
        self.assertEqual((self.target / "controller.py").read_bytes(), self.original["controller.py"])
        self.assertFalse((self.target / "chapter_control.py").exists())

    def test_changed_candidate_fails_before_any_writes(self):
        (self.overlay / "chapter_control.py").write_bytes(b"# changed")
        with self.assertRaises(RuntimeError):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_bad_candidate_syntax_fails_before_any_writes(self):
        raw = b"def broken(\n"
        (self.overlay / "chapter_control.py").write_bytes(raw)
        self.manifest["files"]["chapter_control.py"] = hashlib.sha256(raw).hexdigest()
        self.save_manifest()
        with self.assertRaises(SyntaxError):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_unexpected_existing_module_refuses_overwrite(self):
        (self.target / "chapter_control.py").write_bytes(b"# unknown")
        with self.assertRaises(RuntimeError):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_manifest_cannot_add_extra_path(self):
        self.manifest["files"]["../outside.py"] = "0" * 64
        self.save_manifest()
        with self.assertRaises(RuntimeError):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_manifest_cannot_disagree_with_pinned_original_guard(self):
        self.manifest["baseline"]["controller.py"] = "0" * 64
        self.save_manifest()
        with self.assertRaisesRegex(RuntimeError, "baseline disagrees"):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_linked_original_refused(self):
        path = self.target / "controller.py"
        path.unlink()
        other = self.root / "original.py"
        other.write_bytes(self.original["controller.py"])
        path.symlink_to(other)
        with self.assertRaises(RuntimeError):
            INSTALLER.install(self.package, self.overlay)
        self.assertEqual(other.read_bytes(), self.original["controller.py"])

    def test_changed_resolver_fails_before_any_writes(self):
        (self.target / "media_resolver.py").write_bytes(b"# unknown resolver\n")
        with self.assertRaisesRegex(RuntimeError, "media_resolver.py changed"):
            INSTALLER.install(self.package, self.overlay)
        for name in ("controller.py", "helpers.py"):
            self.assertEqual((self.target / name).read_bytes(), self.original[name])
        self.assertFalse((self.target / "audiobook_metadata.py").exists())

    def test_resolver_output_hash_is_checked_before_any_writes(self):
        self.manifest["files"]["media_resolver.py"] = "0" * 64
        self.save_manifest()
        with self.assertRaisesRegex(RuntimeError, "candidate media_resolver.py hash changed"):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()

    def test_resolver_patch_requires_each_anchor_exactly_once(self):
        for old, _ in INSTALLER.RESOLVER_REPLACEMENTS:
            for raw in (
                self.original["media_resolver.py"].replace(old.encode(), b""),
                self.original["media_resolver.py"] + old.encode(),
            ):
                with self.subTest(anchor=old, raw=raw), self.assertRaises(RuntimeError):
                    INSTALLER.resolver_candidate(raw)

    def test_changed_metadata_helper_fails_before_any_writes(self):
        (self.overlay / "audiobook_metadata.py").write_bytes(b"# unknown helper\n")
        with self.assertRaisesRegex(RuntimeError, "candidate audiobook_metadata.py hash changed"):
            INSTALLER.install(self.package, self.overlay)
        self.assert_originals_intact()


if __name__ == "__main__":
    unittest.main(verbosity=2)

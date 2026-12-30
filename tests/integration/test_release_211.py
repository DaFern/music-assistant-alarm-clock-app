"""Check the whole release independently of the earlier per-feature installers."""

import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release211 import MANIFEST, RECIPE, SITE, OverlayChecks, digest, upstream, verify_installed


class AutoplayPickerOverlayTests(OverlayChecks, unittest.TestCase):
    modules = (
        "controllers/config/core.py",
        "controllers/config/autoplay.py",
    )


class InfiniteMixOverlayTests(OverlayChecks, unittest.TestCase):
    modules = (
        "controllers/player_queues/managed_pool.py",
        "controllers/player_queues/queue_loader.py",
        "controllers/player_queues/playback_tracker.py",
        "controllers/player_queues/infinite_mix.py",
    )


class TvLoginOverlayTests(OverlayChecks, unittest.TestCase):
    modules = (
        "controllers/webserver/auth.py",
        "controllers/webserver/controller.py",
        "controllers/webserver/helpers/tv_login.py",
    )


class TvSpeakerOverlayTests(OverlayChecks, unittest.TestCase):
    modules = ("providers/sendspin/player.py",)


class TrustedSpeakerOverlayTests(OverlayChecks, unittest.TestCase):
    modules = (
        "controllers/player_queues/config.py",
        "controllers/player_queues/controller.py",
        "controllers/player_queues/playback_profile.py",
        "controllers/player_queues/queue_loader.py",
        "controllers/player_queues/strings.json",
        "controllers/streams/audio.py",
        "providers/plex_connect/__init__.py",
        "providers/plex_connect/access.py",
        "providers/plex_connect/queue_sync.py",
        "providers/plex_connect/server.py",
        "providers/plex_connect/setup_flow.py",
        "providers/plex_connect/strings.json",
        "translations/en.json",
        "providers/plex_connect/shared.py",
    )


class ReleaseTests(unittest.TestCase):
    def test_every_patch_roundtrips_to_the_pinned_wheel(self):
        patch = (RECIPE / "server.patch").read_text()
        paths = [line.split()[2].removeprefix("a/") for line in patch.splitlines()
                 if line.startswith("diff --git ")]
        self.assertCountEqual(paths, MANIFEST["files"].keys())
        for name in paths:
            with self.subTest(name=name):
                upstream(name, (SITE / name).read_bytes())

    def test_proof_and_source_drift_fail_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            proof = site / "manifest.json"
            proof.write_text(json.dumps({**MANIFEST, "server": "unknown"}))
            with self.assertRaisesRegex(ValueError, "manifest"):
                verify_installed(proof)
            proof.write_text(json.dumps(MANIFEST))
            verify_installed(proof)
            first = site / next(iter(MANIFEST["files"]))
            first.parent.mkdir(parents=True)
            first.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "module differs"):
                verify_installed(proof, site)

    def test_unsafe_manifest_paths(self):
        checked = runpy.run_path(str(RECIPE / "install.py"))["checked_path"]
        for path in ("music_assistant/../escape", "/outside", "music_assistant//another",
                     "other/file.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                checked(SITE, path)

    def test_failed_or_empty_frontend_run_cannot_generate_proof(self):
        record = runpy.run_path(str(RECIPE / "prepare.py"))["record_build"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.json"
            for passed, failed, success in ((0, 0, True), (1, 1, True), (1, 0, False)):
                report.write_text(json.dumps(dict(success=success, numPassedTests=passed,
                                                  numFailedTests=failed)))
                with self.assertRaises(ValueError):
                    record(root, report)
                self.assertFalse((root / "BUILD_PROOF.json").exists())

    def test_pinned_inputs(self):
        self.assertEqual(MANIFEST["base"], "a94178f4a6bf5df58244fea618fc6e459e044150")
        self.assertEqual(MANIFEST["server"], "1846bf7cba001900a4fa41c8908ba53312b0053d")
        frontend = json.loads((RECIPE / "frontend.json").read_text())
        self.assertEqual(digest((RECIPE / "frontend.patch").read_bytes()), frontend["patch_sha256"])
        self.assertEqual(digest((RECIPE / "server.patch").read_bytes()), MANIFEST["patch_sha256"])
        self.assertEqual(runpy.run_path(str(RECIPE / "prepare.py"))["WHEEL_SHA"],
                         "f9a08bfb49d67ad2a90663d50dd126516e85d50c7eda8a2ee0a42bc49be2500e")

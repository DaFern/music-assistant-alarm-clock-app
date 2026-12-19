"""Guarded local candidate export; no live server or external network access."""

import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import tarfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
INSTALLER = runpy.run_path(str(APP / "install_playback_profile.py"))
BUILDER = runpy.run_path(str(APP / "playback_profile_frontend/build.py"))
FETCHER = runpy.run_path(str(APP / "playback_profile_frontend/fetch.py"))
DIAGNOSTICS = runpy.run_path(str(APP / "playback_profile_frontend/prepare_diagnostics.py"))
READINESS = runpy.run_path(str(APP / "playback_profile_frontend/prepare_readiness.py"))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class InstallerTests(unittest.TestCase):
    def fixture(self, directory):
        root = Path(directory)
        (root / "existing.py").write_text("VALUE = 1\n")
        manifest = {
            "files": {
                "existing.py": {
                    "before": sha(b"VALUE = 1\n"),
                    "after": sha(b"VALUE = 2\n"),
                    "edits": [["VALUE = 1\n", "VALUE = 2\n"]],
                },
                "new.py": {
                    "before": None,
                    "after": sha(b"NEW = True\n"),
                    "content": "NEW = True\n",
                },
            },
        }
        path = root / "manifest.json"
        path.write_text(json.dumps(manifest))
        return root, path, manifest

    def test_validates_existing_and_new_files_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root, manifest, _data = self.fixture(directory)
            result = INSTALLER["transform"](root, manifest)
            self.assertEqual(result[root / "existing.py"], b"VALUE = 2\n")
            self.assertEqual(result[root / "new.py"], b"NEW = True\n")
            self.assertEqual((root / "existing.py").read_text(), "VALUE = 1\n")
            self.assertFalse((root / "new.py").exists())

    def test_refuses_input_output_and_syntax_mismatches_before_any_write(self):
        for fault in ("input", "output", "syntax", "anchor"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root, path, manifest = self.fixture(directory)
                record = manifest["files"]["existing.py"]
                if fault == "input":
                    (root / "existing.py").write_text("VALUE = 0\n")
                elif fault == "output":
                    record["after"] = "0" * 64
                elif fault == "syntax":
                    record["edits"][0][1] = "VALUE = (\n"
                    record["after"] = sha(b"VALUE = (\n")
                else:
                    record["edits"][0][0] = "MISSING"
                path.write_text(json.dumps(manifest))
                before = (root / "existing.py").read_bytes()
                with self.assertRaises((RuntimeError, SyntaxError)):
                    INSTALLER["transform"](root, path)
                self.assertEqual((root / "existing.py").read_bytes(), before)
                self.assertFalse((root / "new.py").exists())

    def test_duplicate_install_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root, manifest, _data = self.fixture(directory)
            for path, raw in INSTALLER["transform"](root, manifest).items():
                path.write_bytes(raw)
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](root, manifest)

    def test_candidate_scope_and_frozen_frontend_patch_are_explicit(self):
        manifest = json.loads((APP / "playback_profile.json").read_text())
        self.assertEqual(manifest["base_release"], "2.10.14-alarmclock.12")
        self.assertEqual(set(manifest["files"]), {
            "controllers/player_queues/" + name for name in (
                "base.py", "controller.py", "state.py", "media_resolver.py",
                "queue_loader.py", "playback_profile.py",
            )
        })
        frontend = APP / "playback_profile_frontend"
        inputs = json.loads((frontend / "manifest.json").read_text())
        self.assertEqual(inputs["source_tag"], "2.17.297.post4")
        self.assertEqual(sha((frontend / "playback-profile.patch").read_bytes()), inputs["patch_sha256"])
        self.assertIn("pnpm-lock.yaml", inputs["build_inputs"])

    def test_frontend_rejects_modified_and_injected_unchanged_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            source = root / "src/original.ts"
            source.write_bytes(b"export const value = 1;\n")
            manifest = {
                "source_files": {"src/original.ts": sha(source.read_bytes())},
                "files": {}, "build_inputs": {},
            }
            BUILDER["verify"](root, manifest, "after")
            source.write_bytes(b"export const value = 2;\n")
            with self.assertRaises(ValueError):
                BUILDER["verify"](root, manifest, "after")
            source.write_bytes(b"export const value = 1;\n")
            (root / "src/injected.ts").write_bytes(b"export const extra = true;\n")
            with self.assertRaises(ValueError):
                BUILDER["verify"](root, manifest, "after")

    def test_frontend_archive_refuses_links_and_traversal(self):
        for name, kind in (
            ("root/../escape", tarfile.REGTYPE), ("root/link", tarfile.SYMTYPE),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                raw = io.BytesIO()
                with tarfile.open(fileobj=raw, mode="w:gz") as archive:
                    member = tarfile.TarInfo(name)
                    member.type = kind
                    member.linkname = "elsewhere"
                    archive.addfile(member)
                with self.assertRaises(ValueError):
                    FETCHER["extract"](raw.getvalue(), Path(directory))

    def test_release_uses_pinned_runtime_and_mandatory_frontend_checks(self):
        docker = (APP / "Dockerfile").read_text()
        self.assertIn("FROM ghcr.io/music-assistant/server@sha256:bc5fc89e943cd4821ee8af1c810a426c95121d9021cc4d8c7fd1105463bf84cc", docker)
        self.assertIn("setuptools==84.2.1 uv==0.13.9", docker)
        self.assertLess(docker.index("pnpm exec vitest run"), docker.index("pnpm build"))
        self.assertLess(docker.index("pnpm build"), docker.index("prepare.py proof /wheel"))
        release = APP / "release211"
        frontend = json.loads((release / "frontend.json").read_text())
        self.assertEqual(sha((release / "frontend.patch").read_bytes()), frontend["patch_sha256"])

    def test_diagnostics_are_guarded_and_based_on_the_unchanged_dot13_sources(self):
        base, diagnostic, candidate = DIAGNOSTICS["load_recipe"]()
        self.assertEqual(diagnostic["base_release"], "2.10.14-alarmclock.13")
        self.assertEqual(base["patch_sha256"], diagnostic["base_patch_sha256"])
        self.assertEqual(base["build_inputs"], candidate["build_inputs"])
        self.assertEqual(base["source_files"], candidate["source_files"])
        self.assertNotEqual(base["wheel"], candidate["wheel"])
        self.assertEqual(candidate["wheel"], diagnostic["wheel"])
        self.assertEqual(candidate["frontend_version"], diagnostic["frontend_version"])
        self.assertEqual(candidate["diagnostics_patch_sha256"], diagnostic["patch_sha256"])
        self.assertEqual(set(diagnostic["files"]), {
            "src/composables/playbackLibrary.ts",
            "src/layouts/default/PlayerOSD/PlaybackLibraryLabel.vue",
            "tests/composables/playbackLibrary.test.ts",
            "tests/composables/playbackLibraryTransport.test.ts",
            "pyproject.toml",
        })
        for name in diagnostic["files"]:
            self.assertEqual(candidate["files"][name], diagnostic["files"][name])
        self.assertIn("release211/frontend.patch", (APP / "Dockerfile").read_text())
        self.assertIn('str(ROOT / "prepare_diagnostics.py")', (
            APP / "playback_profile_frontend/build.py"
        ).read_text())

    def test_diagnostics_reject_recipe_drift_and_unsafe_paths(self):
        recipe = APP / "playback_profile_frontend"
        names = (
            "build.py", "manifest.json", "playback-profile.patch",
            "diagnostics.patch", "diagnostics.json",
        )
        for fault in ("base", "patch", "before", "path"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for name in names:
                    shutil.copy2(recipe / name, root / name)
                if fault == "base":
                    (root / "build.py").write_text("unreviewed\n")
                elif fault == "patch":
                    (root / "diagnostics.patch").write_text("unreviewed\n")
                else:
                    data = json.loads((root / "diagnostics.json").read_text())
                    name = next(iter(data["files"]))
                    if fault == "before":
                        data["files"][name]["before"] = "0" * 64
                    else:
                        data["files"]["../../outside.ts"] = data["files"].pop(name)
                    (root / "diagnostics.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    DIAGNOSTICS["load_recipe"](root)

    def test_readiness_is_a_versioned_label_only_release_on_frozen_dot14(self):
        baseline, readiness, candidate = READINESS["load_recipe"]()
        self.assertEqual(readiness["base_release"], "2.10.14-alarmclock.14")
        self.assertEqual(set(readiness["files"]), READINESS["FILES"])
        self.assertEqual(baseline["build_inputs"], candidate["build_inputs"])
        self.assertEqual(baseline["source_files"], candidate["source_files"])
        self.assertNotEqual(baseline["wheel"], candidate["wheel"])
        self.assertEqual(readiness["wheel"], candidate["wheel"])
        self.assertEqual(readiness["frontend_version"], candidate["frontend_version"])
        self.assertEqual(readiness["patch_sha256"], candidate["readiness_patch_sha256"])
        for name, record in readiness["files"].items():
            expected = baseline["files"].get(name, {}).get("after", baseline["source_files"].get(name))
            self.assertEqual(record["before"], expected)
            self.assertEqual(candidate["files"][name], record)
        self.assertNotIn("readiness", (APP / "playback_profile_frontend/build.py").read_text())
        self.assertIn('readiness_patch_sha256', (APP / "playback_profile_frontend/install.py").read_text())

    def test_readiness_rejects_recipe_drift_and_scope_changes(self):
        recipe = APP / "playback_profile_frontend"
        names = (
            "build.py", "manifest.json", "playback-profile.patch",
            "diagnostics.patch", "diagnostics.json", "prepare_diagnostics.py",
            "readiness.patch", "readiness.json",
        )
        for fault in ("base", "patch", "before", "path"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for name in names:
                    shutil.copy2(recipe / name, root / name)
                if fault == "base":
                    (root / "diagnostics.json").write_text("unreviewed\n")
                elif fault == "patch":
                    (root / "readiness.patch").write_text("unreviewed\n")
                else:
                    data = json.loads((root / "readiness.json").read_text())
                    name = next(iter(data["files"]))
                    if fault == "before":
                        data["files"][name]["before"] = "0" * 64
                    else:
                        data["files"]["../../outside.ts"] = data["files"].pop(name)
                    (root / "readiness.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    READINESS["load_recipe"](root)

    def test_frontend_installer_refuses_missing_or_changed_readiness_provenance(self):
        manifest = READINESS["load_recipe"]()[2]
        for value in (None, "0" * 64):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                main = runpy.run_path(str(APP / "playback_profile_frontend/install.py"))["main"]
                main.__globals__["ROOT"] = root
                (root / "manifest.json").write_text(json.dumps(manifest))
                proof = {name: manifest[name] for name in (
                    "source_commit", "patch_sha256", "wheel", "diagnostics_patch_sha256",
                    "frontend_version",
                )}
                if value is not None:
                    proof["readiness_patch_sha256"] = value
                (root / "BUILD_PROOF.json").write_text(json.dumps(proof))
                with patch("subprocess.run") as install, self.assertRaisesRegex(
                    RuntimeError, "Frontend provenance mismatch: readiness_patch_sha256"
                ):
                    main()
                install.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""Announcement-state release scope, provenance and build-installer checks."""

import hashlib
import difflib
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

APP = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
RECIPE = APP / "announcement_state"
PREPARE = runpy.run_path(str(RECIPE / "prepare.py"))
INSTALL = runpy.run_path(str(APP / "install_announcement_state.py"))


class RecipeTests(unittest.TestCase):
    def fixture(self, root, *, syntax_error=False, missing_anchor=False):
        package, recipe = root / "package", root / "recipe"
        package.mkdir()
        recipe.mkdir()
        shutil.copy2(RECIPE / "prepare.py", recipe / "prepare.py")
        old = "VALUE = 1\n"
        new = "VALUE = (\n" if syntax_error else "VALUE = 2\n"
        patch = ""
        records = {}
        for name in sorted(PREPARE["FILES"]):
            path = package / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(old)
            records[name] = {
                "before": hashlib.sha256(old.encode()).hexdigest(),
                "after": hashlib.sha256(new.encode()).hexdigest(),
            }
            patch += "".join(difflib.unified_diff(
                ("VALUE = 99\n" if missing_anchor else old).splitlines(True),
                new.splitlines(True), fromfile="a/" + name, tofile="b/" + name,
            ))
        guard = package / "guard.py"
        guard.write_text("PRESERVED = True\n")
        manifest = {
            "files": records,
            "preserve": {"guard.py": hashlib.sha256(guard.read_bytes()).hexdigest()},
            "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
        }
        (recipe / "announcement-state.patch").write_text(patch)
        (recipe / "manifest.json").write_text(json.dumps(manifest))
        return package, recipe, manifest

    def test_scope_is_exact_and_the_release_build_is_guarded(self):
        manifest = PREPARE["load_recipe"]()
        self.assertEqual(manifest["base_release"], "2.10.14-alarmclock.15")
        self.assertEqual(set(manifest["files"]), PREPARE["FILES"])
        self.assertEqual(manifest["patch_sha256"], hashlib.sha256(
            (RECIPE / "announcement-state.patch").read_bytes()
        ).hexdigest())
        docker = (APP / "Dockerfile").read_text()
        self.assertIn("RUN python -B /tmp/install_announcement_state.py", docker)
        self.assertLess(docker.index("RUN python -B /tmp/install_playback_profile.py"),
                        docker.index("RUN python -B /tmp/install_announcement_state.py"))
        self.assertIn('version: "2.10.14-alarmclock.18"', (APP / "config.yaml").read_text())
        profile = json.loads((APP / "playback_profile.json").read_text())
        for name, record in profile["files"].items():
            self.assertEqual(manifest["preserve"][name], record["after"])

    def test_build_installer_parses_only_the_reviewed_patch_files(self):
        edits = INSTALL["patch_edits"]((RECIPE / "announcement-state.patch").read_text())
        self.assertEqual(set(edits), PREPARE["FILES"])
        self.assertEqual(sum(len(items) for items in edits.values()), 5)

    def test_build_installer_rejects_duplicate_or_unsupported_patch_headers(self):
        patch = (RECIPE / "announcement-state.patch").read_text()
        for text in (patch + patch, "unreviewed header\n" + patch):
            with self.subTest(text=text[:30]), self.assertRaises(ValueError):
                INSTALL["patch_edits"](text)

    def test_build_installer_returns_verified_candidates_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            package, recipe, _manifest = self.fixture(Path(directory))
            candidates = INSTALL["transform"](package, recipe)
            self.assertEqual(len(candidates), 3)
            for path, raw in candidates.items():
                self.assertEqual(raw, b"VALUE = 2\n")
                self.assertEqual(path.read_bytes(), b"VALUE = 1\n")

    def test_build_installer_preflights_every_input_output_and_anchor(self):
        for fault in ("input", "preserved", "output", "syntax", "anchor"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                package, recipe, manifest = self.fixture(
                    Path(directory), syntax_error=fault == "syntax",
                    missing_anchor=fault == "anchor",
                )
                if fault == "input":
                    (package / "models/player.py").write_text("VALUE = 99\n")
                elif fault == "preserved":
                    (package / "guard.py").write_text("PRESERVED = False\n")
                elif fault == "output":
                    manifest["files"]["models/player.py"]["after"] = "0" * 64
                    (recipe / "manifest.json").write_text(json.dumps(manifest))
                before = {p: p.read_bytes() for p in package.rglob("*.py")}
                with self.assertRaises((ValueError, SyntaxError)):
                    INSTALL["transform"](package, recipe)
                self.assertEqual({p: p.read_bytes() for p in package.rglob("*.py")}, before)

    def test_build_installer_refuses_linked_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            package, recipe, _manifest = self.fixture(Path(directory))
            path = package / "models/player.py"
            saved = Path(directory) / "original.py"
            shutil.copy2(path, saved)
            path.unlink()
            path.symlink_to(saved)
            with self.assertRaisesRegex(ValueError, "Linked package source"):
                INSTALL["transform"](package, recipe)
            self.assertEqual(saved.read_text(), "VALUE = 1\n")

    def test_tampered_patch_or_scope_is_rejected(self):
        for fault in ("patch", "scope", "path", "overlap"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for name in ("manifest.json", "announcement-state.patch"):
                    shutil.copy2(RECIPE / name, root / name)
                manifest = json.loads((root / "manifest.json").read_text())
                if fault == "patch":
                    (root / "announcement-state.patch").write_text("unreviewed\n")
                elif fault == "scope":
                    name = next(iter(manifest["files"]))
                    manifest["files"]["other.py"] = manifest["files"].pop(name)
                elif fault == "path":
                    manifest["preserve"]["../outside.py"] = "0" * 64
                else:
                    manifest["preserve"]["models/player.py"] = "0" * 64
                (root / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    PREPARE["load_recipe"](root)

    def test_source_hash_failure_does_not_modify_the_supplied_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "models").mkdir()
            path = root / "models/player.py"
            path.write_text("unreviewed = True\n")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                PREPARE["verify"](root, PREPARE["load_recipe"](), "before")
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()

"""Verify exact .18 input, isolated .19 alarm changes and rollback fixtures."""
import ast
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import snooze_inputs as inputs

APP = inputs.APP
INSTALL = runpy.run_path(str(APP / "install_guarded_snooze.py"))
ALARM = APP.parent / "alarm-project/prototypes/ma_one_shot"


def methods(source):
    host = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef))
    return {n.name: ast.dump(n) for n in host.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


class GuardedSnoozeTests(unittest.TestCase):
    def test_only_reviewed_queue_methods_change_and_patch_reverses(self):
        original = inputs.controller().encode()
        updated = INSTALL["transform"](inputs.CONTROLLER, original)
        before, after = methods(original), methods(updated)
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual({name for name in after if before[name] != after[name]},
                         {"alarm_start", "alarm_control", "_alarm_release", "alarm_capabilities"})
        self.assertEqual(INSTALL["transform"](inputs.CONTROLLER, updated, reverse=True), original)
        for invalid in (updated, original + b"\n"):
            with self.assertRaises(ValueError):
                INSTALL["transform"](inputs.CONTROLLER, invalid)
        if ALARM.exists():
            expected = methods("class Host:\n" + (ALARM / "alarm_commands.py.txt").read_text())
            self.assertEqual({name: after[name] for name in expected}, expected)

    def test_mixer_drift_fails_before_controller_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            controller = root / inputs.CONTROLLER
            mixer = root / inputs.MIXER
            controller.parent.mkdir(parents=True)
            mixer.parent.mkdir()
            raw = inputs.controller().encode()
            controller.write_bytes(raw)
            mixer.write_bytes(b"unexpected source")
            with self.assertRaisesRegex(ValueError, "one_shot_briefing"):
                INSTALL["install"](root)
            self.assertEqual(controller.read_bytes(), raw)

    def test_release_matches_ci_and_preserves_overlay_order(self):
        recipe = json.loads((APP / "guarded_snooze.json").read_text())
        self.assertEqual(recipe["alarm_commit"], inputs.REV)
        self.assertIn('ref: "a0dc67f67b681c19c1e3dd1578c4f26acee7816a"',
                      (APP.parent / ".github/workflows/alexa-offset-recovery.yml").read_text())
        docker = (APP / "Dockerfile").read_text()
        self.assertLess(docker.index("prepare.py server /overlay"),
                        docker.index("RUN /app/venv/bin/python -B /opt/alarmclock/install.py"))
        files = json.loads((APP / "release211/manifest.json").read_text())["files"]
        for name in (inputs.CONTROLLER, inputs.MIXER):
            self.assertIn("music_assistant/" + name, files)
        if ALARM.exists():
            mixer = (ALARM / "adapter.py").read_bytes()
            previous = INSTALL["transform"](inputs.MIXER, mixer, reverse=True)
            self.assertEqual(INSTALL["transform"](inputs.MIXER, previous), mixer)

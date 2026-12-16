"""Offline additive .10 build guards plus optional actual-image source proof."""

import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "music_assistant_alarm_clock"
INSTALLER = runpy.run_path(str(APP / "install_sleep_aware_replay.py"))


def dot9():
    source = (APP / "chapter_navigation/controller.py").read_text()
    edits = json.loads((APP / "alexa_lost_flow_state.json").read_text())
    for old, new in edits["controllers/player_queues/controller.py"]:
        if source.count(old) != 1:
            raise AssertionError("Pinned .9 input changed")
        source = source.replace(old, new, 1)
    return source


def methods(source):
    host = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef))
    return {node.name: ast.dump(node, include_attributes=False)
            for node in host.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


class InstallerTests(unittest.TestCase):
    def test_complete_input_and_output_hashes_and_syntax(self):
        before = dot9()
        self.assertEqual(hashlib.sha256(before.encode()).hexdigest(), INSTALLER["BEFORE"])
        after = INSTALLER["candidate"](before.encode())
        self.assertEqual(hashlib.sha256(after.encode()).hexdigest(), INSTALLER["AFTER"])
        compile(after, "controller.py", "exec")

    def test_changed_methods_are_explicit_and_all_other_methods_unchanged(self):
        before = methods(dot9())
        after = methods(INSTALLER["candidate"](dot9().encode()))
        self.assertEqual(after.keys() - before.keys(), {"_alarm_replay"})
        changed = {name for name in before if before[name] != after[name]}
        self.assertEqual(changed, set(INSTALLER["METHOD_UPDATES"]))
        for name, expected in INSTALLER["METHOD_UPDATES"].items():
            self.assertEqual(hashlib.sha256(after[name].encode()).hexdigest(), expected)
        self.assertIn("_verify_alexa_flow_restart", after)
        self.assertIn("chapter_compare_and_seek", after)

    def test_different_baseline_and_duplicate_install_fail_closed(self):
        for raw in (dot9().encode() + b"\n", INSTALLER["candidate"](dot9().encode()).encode()):
            with self.assertRaises(RuntimeError):
                INSTALLER["candidate"](raw)

    def test_unknown_anchor_or_existing_helper_fails_closed(self):
        for source in (dot9().replace('"stalled_playback_recovery"', '"other"'),
                       dot9() + "\n    async def _alarm_replay(self): pass\n"):
            with self.assertRaises(RuntimeError):
                INSTALLER["transform"](source)

    def test_capability_signature_and_replay_body_match_reviewed_contract(self):
        source = INSTALLER["candidate"](dot9().encode())
        self.assertIn('"sleep_aware_replay"', source)
        self.assertIn("stop_sequence: int | None = None", source)
        self.assertIn('segment["replayed_stop"] = sequence', source)
        # Entire new helper must be exactly the reviewed template, not a
        # weakened ownership check hidden by method-preservation allowances.
        actual = methods(source)["_alarm_replay"]
        expected = methods("class Host:\n" + INSTALLER["REPLAY"])["_alarm_replay"]
        self.assertEqual(actual, expected)

    def test_installed_controller_in_native_image_when_available(self):
        if os.environ.get("SLEEP_AWARE_NATIVE_PROOF") != "1":
            self.skipTest("Actual MA package is checked by native image CI")
        spec = importlib.util.find_spec("music_assistant")
        if spec is None or spec.origin is None:
            self.fail("MA package missing from the native image")
        package = Path(spec.origin).parent
        profile = json.loads((APP / "playback_profile.json").read_text())["files"][
            "controllers/player_queues/controller.py"
        ]
        self.assertEqual(profile["before"], INSTALLER["AFTER"])
        stream = runpy.run_path(str(APP / "stream_state/provenance.py"))
        expected = stream["expected_digest"](
            "controllers/player_queues/controller.py", profile["after"]
        )
        snooze = runpy.run_path(str(APP / "install_guarded_snooze.py"))
        expected = snooze["expected_digest"]("controllers/player_queues/controller.py", expected)
        self.assertEqual(hashlib.sha256((
            package / "controllers/player_queues/controller.py").read_bytes()).hexdigest(),
            expected)


if __name__ == "__main__":
    unittest.main()

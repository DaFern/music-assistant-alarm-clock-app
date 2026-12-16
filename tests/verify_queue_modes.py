"""Verify exact tested command ASTs in the built app, retaining recovery hooks."""
import ast
import inspect
import os
from pathlib import Path
import runpy

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
import music_assistant.controllers.streams.audio as audio


def methods(source, *, chapter_pause_lock=False):
    tree = ast.parse(source)
    host = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    if chapter_pause_lock:
        # Chapter CAS serializes Pause with the same playback lock. Allow only
        # this exact new decorator; keep the pinned Pause body and all other
        # alarm/control ASTs under the original strict comparison.
        pause = next(node for node in host.body if isinstance(node, ast.AsyncFunctionDef)
                     and node.name == "pause")
        assert not any(isinstance(node, ast.Name) and node.id == "handle_play_action"
                       for node in pause.decorator_list)
        pause.decorator_list.append(ast.Name(id="handle_play_action", ctx=ast.Load()))
    return {node.name: ast.dump(node, include_attributes=False)
            for node in host.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


workspace = Path(__file__).resolve().parents[1]
alarm_project = Path(os.environ.get("ALARM_PROJECT_ROOT", workspace / "alarm-project"))
root = alarm_project / "prototypes/ma_one_shot"
inputs = runpy.run_path(str(workspace / "tests/sleep_aware/snooze_inputs.py"))
commands = inputs["tested_template"](root, inputs["CONTROLLER"])
expected = methods("class Host:\n" + (root / "test_commands.py.txt").read_text()
                   + "\n" + commands)
installed = methods(inspect.getsource(PlayerQueuesController))
for name, body in expected.items():
    assert installed.get(name) == body, f"Installed method differs: {name}"
builder = runpy.run_path(str(root / "build_patch.py"))
fixture = (alarm_project / "tests/fixtures/pinned_queue_controls.py.txt").read_text()
controls = methods("class Host:\n" + builder["external_command_hooks"](fixture),
                   chapter_pause_lock=True)
for name, body in controls.items():
    assert installed.get(name) == body, f"Installed queue control differs: {name}"
assert callable(PlayerQueuesController.recover_alexa_flow)
assert "remember_flow(" in inspect.getsource(audio)
manifest = (workspace / "music_assistant_alarm_clock/config.yaml").read_text()
assert 'name: "Music Assistant"' in manifest
assert 'panel_title: "Music Assistant"' in manifest
assert "panel_icon: mdi:music-assistant" in manifest
assert "slug: music_assistant_alarm_clock" in manifest
print("All tested alarm methods and Alexa recovery hooks verified")

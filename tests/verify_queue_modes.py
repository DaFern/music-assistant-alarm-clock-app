"""Verify exact tested command ASTs in the built app, retaining recovery hooks."""
import ast
import inspect
import os
from pathlib import Path
import hashlib
from release211 import MANIFEST

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
import music_assistant.controllers.streams.audio as audio


def methods(source):
    tree = ast.parse(source)
    host = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    return {node.name: ast.dump(node, include_attributes=False)
            for node in host.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def adapt_commands(source):
    """Allow only the four fail-closed checks, account argument and feature ordering."""
    for call, message in (
        ("capability = await self.briefing_test_capabilities(queue_id)", "Briefing capability"),
        ("result = await self.briefing_test_capabilities(queue_id, preserve_queue=True)", "Alarm capability"),
        ("capability = await self.alarm_capabilities(queue_id)", "Alarm capability"),
        ('status = await self.alarm_control(queue_id, run_id, "status")', "Alarm ownership"),
    ):
        assert source.count(call) == 1, call
        source = source.replace(call, call + f'\n        if {call.split()[0]} is None:\n'
                                f'            raise InvalidDataError("{message} check unavailable")')
    source = source.replace('                "stalled_playback_recovery",\n', '')
    source = source.replace('                "guarded_snooze",',
                            '                "guarded_snooze", "stalled_playback_recovery",')
    return source.replace('build_queue_item(queue_id, media)',
                          'build_queue_item(queue_id, media, userid=self._queue_data[queue_id].userid)')


workspace = Path(__file__).resolve().parents[1]
alarm_project = Path(os.environ.get("ALARM_PROJECT_ROOT", workspace / "alarm-project"))
root = alarm_project / "prototypes/ma_one_shot"
expected = methods(adapt_commands("class Host:\n" + (root / "test_commands.py.txt").read_text()
                   + "\n" + (root / "alarm_commands.py.txt").read_text()))
installed = methods(inspect.getsource(PlayerQueuesController))
# The installed alarm_start extends the prototype with guarded load recovery.
assert "alarm_start" in expected
for name, body in expected.items():
    if name == "alarm_start":
        continue
    assert installed.get(name) == body, f"Installed method differs: {name}"
for name in ("pause", "stop", "alarm_start", "_alarm_idle", "_play_index"):
    assert hashlib.sha256(installed[name].encode()).hexdigest() == MANIFEST["queue_methods"][name]
for name in ("pause", "stop"):
    source = inspect.getsource(inspect.unwrap(getattr(PlayerQueuesController, name)))
    assert source.index("_capture_alarm_external_command(") < source.index("cancel_queue(")
    assert "_confirm_alarm_external_command(alarm_command, alarm_command_succeeded)" in source
assert callable(PlayerQueuesController.recover_alexa_flow)
assert "remember_flow(" in inspect.getsource(audio)
manifest = (workspace / "music_assistant_alarm_clock/config.yaml").read_text()
assert 'name: "Music Assistant"' in manifest
assert 'panel_title: "Music Assistant"' in manifest
assert "panel_icon: mdi:music-assistant" in manifest
assert "slug: music_assistant_alarm_clock" in manifest
print("All tested alarm methods and Alexa recovery hooks verified")

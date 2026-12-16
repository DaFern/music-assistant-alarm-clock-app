"""Generate reversible .19 edits from the two pinned alarm source revisions."""
import difflib
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

APP = Path(__file__).resolve().parents[2] / "music_assistant_alarm_clock"
REV = "8b1bfa036558a269f79da8870a46a6d51948c20e"
CONTROLLER = "controllers/player_queues/controller.py"
MIXER = "helpers/one_shot_briefing.py"


def tested_template(root, module):
    """Advance the workflow's frozen a04addd inputs to the exact 8b1bfa0 sources."""
    name, expected = {
        CONTROLLER: ("alarm_commands.py.txt", "7fe8dcafe8de80afe965ba61a4caebed2def0f44ec9f5994d56363df2080f4d5"),
        MIXER: ("adapter.py", "bc23bf6502c1372734f81bd88d5a6f3fcc973d5eb873c286d0adae99158050a6"),
    }[module]
    text = (root / name).read_text()
    for old, new in json.loads((APP / "guarded_snooze.json").read_text())["files"][module]["edits"]:
        if text.count(old) != 1:
            raise ValueError(f"Unexpected alarm fixture: {name}")
        text = text.replace(old, new, 1)
    if hashlib.sha256(text.encode()).hexdigest() != expected:
        raise ValueError(f"Fixture differs from {REV}: {name}")
    return text


def controller():
    fixture = runpy.run_path(str(Path(__file__).with_name("test_installer.py")))
    text = fixture["INSTALLER"]["candidate"](fixture["dot9"]().encode())
    profile = json.loads((APP / "playback_profile.json").read_text())
    stream = runpy.run_path(str(APP / "stream_state/prepare.py"))
    for edits in (profile["files"][CONTROLLER]["edits"], stream["EDITS"][CONTROLLER]):
        for old, new in edits:
            if text.count(old) != 1:
                raise ValueError("Ambiguous controller input")
            text = text.replace(old, new, 1)
    return text


def recipe(repo):
    def source(rev, name):
        return subprocess.check_output(["git", "-C", repo, "show",
            f"{rev}:prototypes/ma_one_shot/{name}"], text=True)

    def digest(text):
        return hashlib.sha256(text.encode()).hexdigest()

    files = {}
    for path, name in ((CONTROLLER, "alarm_commands.py.txt"), (MIXER, "adapter.py")):
        before, after = source(REV + "^", name), source(REV, name)
        raw = controller() if path == CONTROLLER else before
        left, right = before.splitlines(True), after.splitlines(True)
        changes = difflib.SequenceMatcher(None, left, right, autojunk=False)
        edits = []
        text = raw
        for group in changes.get_grouped_opcodes(2):
            old = "".join(left[group[0][1]:group[-1][2]])
            new = "".join(right[group[0][3]:group[-1][4]])
            if text.count(old) != 1:
                raise ValueError(f"Missing or ambiguous anchor: {old}")
            text = text.replace(old, new, 1)
            edits.append([old, new])
        files[path] = {"before": digest(raw), "after": digest(text), "edits": edits}
    return {"alarm_commit": REV, "files": files}


if __name__ == "__main__":
    print(json.dumps(recipe(sys.argv[1]), indent=2))

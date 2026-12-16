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

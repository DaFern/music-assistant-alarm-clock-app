"""Offline release checks shared by native image tests and disposable wheel audits."""

import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import runpy
import shutil
import tempfile

import music_assistant

RECIPE = Path(__file__).resolve().parents[1] / "music_assistant_alarm_clock/release211"
SITE = Path(music_assistant.__file__).resolve().parent.parent
MANIFEST = json.loads((RECIPE / "manifest.json").read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_installed(proof, site=SITE):
    if importlib.metadata.version("music-assistant") != "2.11.1":
        raise ValueError("Wrong server version")
    if json.loads(proof.read_text()) != MANIFEST:
        raise ValueError("Installed manifest differs from release")
    if digest((RECIPE / "server.patch").read_bytes()) != MANIFEST["patch_sha256"]:
        raise ValueError("Wrong server patch")
    actual = {}
    for name, record in MANIFEST["files"].items():
        path = site / name
        if path.resolve() != path or digest(path.read_bytes()) != record["after"]:
            raise ValueError(f"Installed module differs: {name}")
        actual[name] = record["after"]
    return actual


def upstream(name, installed):
    """Recover wheel bytes from the reviewed Git hunks without Git in the final image."""
    record = MANIFEST["files"][name]
    if digest(installed) != record["after"]:
        raise ValueError(f"Unexpected installed source: {name}")
    patch = (RECIPE / "server.patch").read_text()
    section = patch.split(f"diff --git a/{name} b/{name}\n")[1].split("diff --git ", 1)[0]
    lines = installed.decode().splitlines(keepends=True)
    hunks = re.split(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@[^\n]*\n",
                     section, flags=re.MULTILINE)
    for start, body in reversed(list(zip(hunks[1::2], hunks[2::2], strict=True))):
        # Git also accepts a bare newline as an empty context line.
        changes = [" \n" if line == "\n" else line for line in body.splitlines(keepends=True)]
        old = [line[1:] for line in changes if line[0] in " -"]
        new = [line[1:] for line in changes if line[0] in " +"]
        index = int(start) - bool(new)
        if lines[index:index + len(new)] != new:
            raise ValueError(f"Patch context differs: {name}")
        lines[index:index + len(new)] = old
    raw = "".join(lines).encode()
    if record["before"] is None and not raw:
        return None
    if digest(raw) != record["before"]:
        raise ValueError(f"Wheel source mismatch: {name}")
    return raw


class OverlayChecks:
    """Exercise the real installer on each feature's exact initial and final sources."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.target, self.overlay = root / "site", root / "overlay"
        self.recipe = root / "manifest.json"
        self.records = {f"music_assistant/{name}": MANIFEST["files"][f"music_assistant/{name}"]
                        for name in self.modules}
        self.recipe.write_text(json.dumps({"files": self.records}))
        shutil.copy(RECIPE / "install.py", root)
        self.install = runpy.run_path(str(root / "install.py"))["install"]
        for name in self.records:
            raw = (SITE / name).read_bytes()
            source = upstream(name, raw)
            for directory, content in ((self.overlay, raw), (self.target, source)):
                path = directory / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if content is not None:
                    path.write_bytes(content)
        self.last = next(reversed(self.records))

    def snapshot(self):
        return {p: p.read_bytes() for p in self.target.rglob("*") if p.is_file()}

    def reject(self, error=ValueError):
        before = self.snapshot()
        with self.assertRaises(error):
            self.install(self.target, self.overlay)
        self.assertEqual(self.snapshot(), before)

    def test_exact_roundtrip_and_duplicate_rejection(self):
        self.install(self.target, self.overlay)
        for name in self.records:
            self.assertEqual((self.target / name).read_bytes(), (SITE / name).read_bytes())
        self.reject()

    def test_drift_in_late_input_or_preexisting_helper(self):
        (self.target / self.last).write_bytes(b"unexpected")
        self.reject()

    def test_late_candidate_corruption(self):
        (self.overlay / self.last).write_bytes(b"unexpected")
        self.reject()

    def test_missing_and_extra_modules(self):
        extra = self.overlay / "music_assistant/extra.py"
        extra.touch()
        self.reject()
        extra.unlink()
        (self.overlay / self.last).unlink()
        self.reject()

    def test_matching_hash_does_not_bypass_syntax_check(self):
        raw = b"broken = ("
        (self.overlay / self.last).write_bytes(raw)
        records = {**self.records, self.last: {**self.records[self.last], "after": digest(raw)}}
        self.recipe.write_text(json.dumps({"files": records}))
        self.reject(SyntaxError)

    def test_linked_input_and_candidate_rejected(self):
        name = next(n for n, record in self.records.items() if record["before"])
        for directory in (self.target, self.overlay):
            path = directory / name
            saved = path.rename(directory.parent / "saved")
            path.symlink_to(saved)
            self.reject()
            path.unlink()
            saved.rename(path)

    def test_missing_upstream_file(self):
        name = next(n for n, record in self.records.items() if record["before"])
        (self.target / name).unlink()
        self.reject()

    def test_unreviewed_manifest_scope(self):
        self.recipe.write_text(json.dumps({"files": {n: r for n, r in self.records.items()
                                                      if n != self.last}}))
        self.reject()

"""Boot the published digest with isolated, disposable container data."""

import json
import subprocess
import sys
import time
import urllib.request

image, platform = sys.argv[1:]
name = "alarmclock-ci-smoke"


def run(*args, **kwargs):
    return subprocess.check_output(["docker", *args], text=True, **kwargs)


try:
    run("run", "-d", "--name", name, "--platform", platform,
        "-p", "127.0.0.1:18095:8095", image)
    for attempt in range(120):
        if run("inspect", "-f", "{{.State.Running}}", name).strip() != "true":
            raise RuntimeError("Container exited before readiness")
        try:
            with urllib.request.urlopen("http://127.0.0.1:18095", timeout=3) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(2)
    else:
        raise RuntimeError("No HTTP readiness within 240 seconds")
    script = """
import hashlib, importlib.util, importlib.metadata, json, subprocess
from pathlib import Path
from types import SimpleNamespace
from music_assistant.providers.plex_connect import plextv
from music_assistant.providers.plex_connect.queue_client import PlayerQueueClient
from music_assistant.providers.plex.profiles import (
    PlexHomeProfile, PlexProfileAuthError, authorize_home_profile, verify_profile_identity,
)
root = Path(importlib.util.find_spec('music_assistant').origin).resolve().parent.parent
m = json.loads((root/'alarmclock-build.json').read_text())
for name, hashes in m['files'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest() == hashes['after'], name
assert 'restore_playback' in (root/'music_assistant/controllers/player_queues/controller.py').read_text()
assert m['revision'] == '4a57a28ee9b3b99ac9bd8e489f93440e640f0d70'
assert m['base_revision'] == 'a7af18f396439d2557a64c4d192b06c8ea56e6d7'
assert importlib.metadata.version('music-assistant') == '2.10.14'
for package, version in [('aiohttp', '3.14.4'), ('certifi', '2026.10.19'), ('pillow', '13.0.0')]:
    assert importlib.metadata.version(package) == version, package
assert Path('/usr/bin/tini').is_file()
airplay = list((root/'music_assistant/providers/airplay/bin').glob('cliairplay-linux-*'))
assert len(airplay) == 1
subprocess.run([str(airplay[0]), '--check'], check=True)
assert callable(PlayerQueueClient.query)
child = SimpleNamespace(id=2, authToken='ci-child')
owner = SimpleNamespace(id=1, authToken='ci-owner', switchHomeUser=lambda user, pin=None: child)
selected = authorize_home_profile(owner, PlexHomeProfile('2', 'Child', user=object()))
assert selected is child
try:
    verify_profile_identity(owner, '2')
except PlexProfileAuthError:
    pass
else:
    raise AssertionError('Plex Home identity check accepted the owner')
print(json.dumps(m))
"""
    print(run("exec", name, "/app/venv/bin/python", "-c", script))
    print(json.dumps({"platform": platform, "image": image, "http_ready": True}))
finally:
    subprocess.run(["docker", "logs", name], check=False)
    subprocess.run(["docker", "rm", "-fv", name], check=False)

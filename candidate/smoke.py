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
import asyncio, hashlib, importlib.util, importlib.metadata, json, subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from plexapi.exceptions import Unauthorized
from music_assistant.models.setup_flow import AbortFlow
from music_assistant.providers.plex import setup_flow as plex_setup
from music_assistant.providers.plex.constants import (
    AUTH_TOKEN_UNAUTH, CONF_LOCAL_SERVER_IP, CONF_LOCAL_SERVER_PORT,
    CONF_LOCAL_SERVER_SSL, CONF_LOCAL_SERVER_VERIFY_CERT,
)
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
assert m['revision'] == '6beb203123a01337161d13262cccff91ba28fd38'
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
async def require_clear_auth_abort():
    async def progress(awaitable, **kwargs):
        return await awaitable
    session = SimpleNamespace(
        context=SimpleNamespace(setup_data={}, instance_id=None),
        mass=SimpleNamespace(),
        progress_until=progress,
        finish=AsyncMock(),
    )
    server = {
        CONF_LOCAL_SERVER_IP: '192.0.2.1', CONF_LOCAL_SERVER_PORT: 32400,
        CONF_LOCAL_SERVER_SSL: False, CONF_LOCAL_SERVER_VERIFY_CERT: True,
    }
    with (
        patch.object(plex_setup, '_discover_servers', AsyncMock(return_value=(None, None))),
        patch.object(plex_setup, '_collect_server', AsyncMock(return_value=server)),
        patch.object(plex_setup, '_authenticate', AsyncMock(return_value=AUTH_TOKEN_UNAUTH)),
        patch.object(plex_setup, 'get_section_info', AsyncMock(side_effect=Unauthorized('ci-401'))),
    ):
        try:
            await plex_setup.run_setup(session)
        except AbortFlow as error:
            assert error.reason == 'authentication_required'
        else:
            raise AssertionError('Local Plex rejection did not produce authentication_required')
    session.finish.assert_not_awaited()
asyncio.run(require_clear_auth_abort())
catalog = json.loads((root/'music_assistant/translations/en.json').read_text())
message = catalog['provider.plex.setup_flow.abort.authentication_required']
assert 'Plex authentication is required' in message
assert 'Plex account (recommended)' in message
print(json.dumps(m))
"""
    print(run("exec", name, "/app/venv/bin/python", "-c", script))
    print(json.dumps({"platform": platform, "image": image, "http_ready": True}))
finally:
    subprocess.run(["docker", "logs", name], check=False)
    subprocess.run(["docker", "rm", "-fv", name], check=False)

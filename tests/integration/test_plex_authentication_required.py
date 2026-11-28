"""Verify the clear Plex authentication error in the final installed app image."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from plexapi.exceptions import Unauthorized
from music_assistant.models.setup_flow import AbortFlow
from music_assistant.providers.plex import setup_flow
from music_assistant.providers.plex.constants import (
    AUTH_TOKEN_UNAUTH,
    CONF_LOCAL_SERVER_IP,
    CONF_LOCAL_SERVER_PORT,
    CONF_LOCAL_SERVER_SSL,
    CONF_LOCAL_SERVER_VERIFY_CERT,
)


class PlexAuthenticationMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejected_local_connection_aborts_with_authentication_required(self):
        async def progress(awaitable, **_kwargs):
            return await awaitable

        session = SimpleNamespace(
            context=SimpleNamespace(setup_data={}, instance_id="existing-source"),
            mass=SimpleNamespace(), progress_until=progress, finish=AsyncMock(),
        )
        server = {
            CONF_LOCAL_SERVER_IP: "192.0.2.1", CONF_LOCAL_SERVER_PORT: 32400,
            CONF_LOCAL_SERVER_SSL: False, CONF_LOCAL_SERVER_VERIFY_CERT: True,
        }
        with (
            patch.object(setup_flow, "_discover_servers", AsyncMock(return_value=(None, None))),
            patch.object(setup_flow, "_collect_server", AsyncMock(return_value=server)),
            patch.object(setup_flow, "_authenticate", AsyncMock(return_value=AUTH_TOKEN_UNAUTH)),
            patch.object(
                setup_flow, "get_section_info",
                AsyncMock(side_effect=Unauthorized("offline-server-rejection")),
            ),
            self.assertRaises(AbortFlow) as caught,
        ):
            await setup_flow.run_setup(session)
        self.assertEqual(caught.exception.reason, "authentication_required")
        session.finish.assert_not_awaited()

    def test_installed_catalog_explains_how_to_sign_in(self):
        root = Path(importlib.util.find_spec("music_assistant").origin).parent
        catalog = json.loads((root / "translations/en.json").read_text())
        message = catalog["provider.plex.setup_flow.abort.authentication_required"]
        self.assertIn("Plex authentication is required", message)
        self.assertIn("Plex account (recommended)", message)

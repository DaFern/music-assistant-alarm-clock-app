"""Run the identical delayed-stop handoff counterexample on original/candidate packages."""

import asyncio
import json
import random
import socket
from unittest.mock import patch

if __name__ == "__main__":
    # alexapy chooses its backoff seed when the decorator is imported. Give the
    # two separate original/candidate processes identical fake retry intervals.
    random.seed(1701)
    from handoff_harness import Handoff

    attempts = []

    def denied(*_args, **_kwargs):
        attempts.append("blocked")
        raise OSError("Outbound connections forbidden in local reproduction")

    with (
        patch.object(socket.socket, "connect", denied),
        patch.object(socket.socket, "connect_ex", denied),
    ):
        result = asyncio.run(Handoff().run_race())
    result["blocked_connection_attempts"] = len(attempts)
    result["device_io"] = "fake transport only; no live device commands"
    print(json.dumps(result, indent=2))

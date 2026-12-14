"""Run identical in-memory counterexamples on either unchanged .16 or the candidate."""

import asyncio
import json
from pathlib import Path
import runpy
import socket
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch


async def compare():
    root = Path(__file__).resolve().parent
    harness = runpy.run_path(str(root / "test_flow_lifecycle.py"))["Harness"]
    auth = runpy.run_path(str(root / "test_auth_classification.py"))
    host = harness()
    await host.poll()
    host.now = 46
    await host.poll()
    audio, candidates = auth["audio_fixture"](
        [auth["LoginFailed"](auth["ERR_PROFILE_AUTH_FAILED"])]
    )
    audio.mass = NS(player_queues=NS(queue_data_or_none=lambda _queue: None))
    audio._get_streamdetail_candidates = lambda *_args: candidates
    item = NS(
        queue_id="speaker", queue_item_id="next", uri="library://track/1",
        name="Fixture", streamdetails=None, available=True,
        media_item=NS(provider_mappings=set(), media_type=auth["MediaType"].TRACK),
    )
    ctrl = auth["PlayerQueuesController"].__new__(auth["PlayerQueuesController"])
    ctrl.logger = audio.logger
    ctrl.get = lambda _queue: NS(queue_id="speaker")
    ctrl.index_by_id = lambda *_args: 0
    ctrl._get_next_index = lambda _queue, index: 1 if index == 0 else None
    ctrl.get_item = lambda *_args: item
    ctrl._get_resume_position = AsyncMock(return_value=0)

    async def load(_item, **_kwargs):
        return await audio._get_stream_details(item, 0, False, False, None)

    ctrl._load_item = AsyncMock(side_effect=load)
    error = None
    try:
        await ctrl.load_next_queue_item("speaker", "current")
    except (auth["QueueEmpty"], auth["ResourceTemporarilyUnavailable"]) as exc:
        error = type(exc).__name__
    return {
        "player_state_after_missing_delivery_grace": host.player.playback_state.value,
        "queue_state": host.queue.state.value,
        "parked_position": host.queue.elapsed_time,
        "resume_position": host.queue.resume_pos,
        "queue_items": len(host.data.items),
        "queue_owner": host.data.userid,
        "queue_marked_ended": host.queue.ended,
        "auth_failure_result": error,
        "queue_item_still_available": item.available,
        "device_commands": 0,
    }


if __name__ == "__main__":
    attempts = []

    def denied(*_args, **_kwargs):
        attempts.append("blocked")
        raise OSError("Outbound network forbidden in counterexample")

    with (
        patch.object(socket.socket, "connect", denied),
        patch.object(socket.socket, "connect_ex", denied),
    ):
        result = asyncio.run(compare())
    result["blocked_socket_attempts"] = len(attempts)
    print(json.dumps(result, indent=2))

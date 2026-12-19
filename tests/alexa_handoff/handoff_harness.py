"""Deterministic handoff deadlines and real .17 announcement/Alexa paths with fake I/O."""

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from types import MethodType, SimpleNamespace as NS
import weakref
from unittest.mock import AsyncMock, Mock, patch

from alexapy import AlexaAPI
from music_assistant.constants import ATTR_ANNOUNCEMENT_IN_PROGRESS
from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant.controllers.player_queues.helpers import handle_play_action
from music_assistant.controllers.player_queues.state import PlayerQueueData
from music_assistant.controllers.players import announcements as announcements_module
from music_assistant.controllers.players import locks as controller_module
from music_assistant.controllers.players.controller import PlayerController
from music_assistant.providers.alexa import AlexaPlayer
from music_assistant.providers.alexa.echo_state import EchoPlaybackState
from music_assistant_models.constants import PLAYER_CONTROL_NONE
from music_assistant_models.enums import MediaType, PlaybackState, PlayerFeature, PlayerType
from music_assistant_models.player import PlayerMedia
from music_assistant_models.player_queue import PlayerQueue
from music_assistant_models.queue_item import QueueItem

TIMEOUT_BUDGET = ContextVar("handoff_timeout_budget", default=None)


class BudgetTimeout:
    """Expose the production timeout budget; the test lock controls boundary expiry."""

    def __init__(self, seconds):
        self.seconds = seconds

    async def __aenter__(self):
        self.token = TIMEOUT_BUDGET.set(self.seconds)
        return self

    async def __aexit__(self, *_args):
        TIMEOUT_BUDGET.reset(self.token)


class BudgetLock:
    """Use a real asyncio mutex, but expire the short/legacy waits without wall-clock sleeps."""

    def __init__(self, *, expire_all=False, expire_legacy=True):
        self.inner = asyncio.Lock()
        self.expire_all = expire_all
        self.expire_legacy = expire_legacy
        self.attempts = []
        self.second_wait = asyncio.Event()
        self.before_expiry = None

    async def acquire(self):
        budget = TIMEOUT_BUDGET.get()
        self.attempts.append(budget)
        if not self.inner.locked():
            return await self.inner.acquire()
        if budget == 5:
            raise TimeoutError("controlled initial 5-second boundary")
        self.second_wait.set()
        if self.before_expiry:
            self.before_expiry()
        if self.expire_all or self.expire_legacy and budget == 25:
            raise TimeoutError("controlled second-stage boundary")
        return await self.inner.acquire()

    def release(self):
        self.inner.release()

    def locked(self):
        return self.inner.locked()


def basic_controller(domain="alexa"):
    controller = PlayerController.__new__(PlayerController)
    controller._players = {
        "speaker": NS(
            player_id="speaker", name="Speaker", synced_to=None, active_group=None, provider=NS(domain=domain),
            state=NS(active_group=None, synced_to=None),
        ),
    }
    controller._player_command_locks = {}
    controller._lock_holders = {}
    controller._task_held_locks = weakref.WeakKeyDictionary()
    controller.logger = Mock()
    controller.get_player = lambda player_id, *_args, **_kwargs: controller._players.get(player_id)
    return controller


@contextmanager
def controlled_acquisition():
    proxy = NS(
        Lock=BudgetLock, current_task=asyncio.current_task, timeout=BudgetTimeout, format_call_graph=asyncio.format_call_graph,
    )
    with patch.object(controller_module, "asyncio", proxy):
        yield


class QueueDispatch:
    """Keep the actual queue-action lock/refcount decorator; fake the media resolution only."""

    def __init__(self, host):
        self.host = host
        self.mass = host.mass
        self._queue_data = {"speaker": host.data}
        self.signal_update = Mock()
        self.on_player_update = Mock()
        self._chapters = NS(note_action=Mock())

    _show_play_action = PlayerQueuesController._show_play_action

    @handle_play_action
    async def request_playlist(self, queue_id):
        self.host.trace.append("playlist body entered")
        await self.mass.players.play_media(queue_id, self.host.music)


class Handoff:
    """Real announcement prepare/dispatch/restore plus real Alexa stop/play and real locks."""

    def __init__(self):
        self.host = host = basic_controller()
        self.trace = []
        self.old_stop_started = asyncio.Event()
        self.release_old_stop = asyncio.Event()
        self.lock = BudgetLock()
        host._player_command_locks["playback_speaker"] = self.lock
        self.book = PlayerMedia(
            uri="library://audiobook/1", title="Parked book", media_type=MediaType.AUDIOBOOK,
            source_id="speaker",
        )
        self.music = PlayerMedia(
            uri="library://track/1", title="New playlist", media_type=MediaType.TRACK,
            source_id="speaker",
        )
        self.late_stop_hit_new_music = False
        self.stop_count = 0
        self.retry_waits = []
        self.http_attempts = 0
        self.render = NS(
            wait_ready=AsyncMock(return_value=True),
            wait_finished=AsyncMock(return_value=2.0),
        )
        self.player = player = NS(
            player_id="speaker", display_name="Speaker", available=True, private=False,
            protocol_parent_id=None,
            supported_features={PlayerFeature.PLAY_MEDIA, PlayerFeature.PAUSE},
            extra_data={}, _echo_reports=EchoPlaybackState(),
            _attr_current_media=self.book, current_media=self.book,
            _attr_playback_state=PlaybackState.PAUSED,
            _attr_elapsed_time=48, _attr_elapsed_time_last_updated=0,
            _last_stream_url="https://example.test/flow/old/speaker/book/speaker.mp3",
            state=NS(
                type=PlayerType.PLAYER, name="Speaker", playback_state=PlaybackState.PAUSED,
                power_control=PLAYER_CONTROL_NONE, powered=True, synced_to=None,
                active_group=None, active_source="speaker", current_media=self.book,
                group_members=[], volume_control=PLAYER_CONTROL_NONE, volume_muted=False,
            ),
            logger=host.logger,
        )
        host._players["speaker"] = player
        item = QueueItem("speaker", "book", "Parked book", 1000)
        self.queue = queue = PlayerQueue(
            queue_id="speaker", active=True, display_name="Speaker", available=True,
            items=1, state=PlaybackState.PAUSED, current_item=item, current_index=0,
            elapsed_time=48, resume_pos=48,
        )
        self.data = PlayerQueueData(
            queue=queue, items=[item], userid="charlotte", playback_profile_known=True,
        )
        self.mass = mass = NS(players=host)
        host.mass = mass
        provider = NS(
            domain="alexa", mass=mass, config=NS(get_value=Mock(return_value="en-US")),
            get_intent_utterance=AsyncMock(
                side_effect=lambda _intent, default: default,
            ),
        )
        player.provider = provider
        player.name = player.display_name
        player.player = player
        player.type = PlayerType.PLAYER
        player.synced_to = player.active_group = None
        player.protocol_id = player._skill_player_id = "speaker"
        player._playback_generation = 0
        player._skill_request_lock = asyncio.Lock()
        player._track_timing = MethodType(AlexaPlayer._track_timing, player)
        player._skill_keeps_screen_open = False
        player._send_to_open_screen = AsyncMock(return_value=False)
        player._hold_position = Mock()
        player.offline_by_power_control = False
        player.own_protocol = None
        player.underlying_protocol_id = None
        player.announcement_features = set()
        player.volume_level = None
        host._power_on_switched_off_player = AsyncMock(return_value=player)
        host._announces_in_place = Mock(return_value=False)
        player.power_control = player.volume_control = PLAYER_CONTROL_NONE
        player.powered = True
        player.group_members = []
        player.active_source = "speaker"
        player.playback_state = player.state.playback_state
        player.volume_muted = False
        host._resolve_ready_announce_player = AsyncMock(return_value=None)
        player.attached_protocols = {"speaker": player}
        player.resolve_output_protocol = lambda: player
        player.mass = mass
        player.stop = MethodType(AlexaPlayer.stop, player)
        player.pause = MethodType(AlexaPlayer.pause, player)
        player.play_media = MethodType(AlexaPlayer.play_media, player)
        player.on_announcement_finished = MethodType(AlexaPlayer.on_announcement_finished, player)
        player.update_state = Mock(side_effect=self.publish)
        player.api = NS(run_custom=AsyncMock(side_effect=self.amazon_command))

        async def resolve(_player_id, media):
            if media.media_type == MediaType.ANNOUNCEMENT:
                return "https://example.test/announcement/speaker.mp3"
            return "https://example.test/flow/new/speaker/music/speaker.mp3"

        mass.streams = NS(
            announcement_renderer=NS(
                register=Mock(return_value=self.render), get=Mock(return_value=self.render),
                unregister=AsyncMock(),
            ),
            resolve_stream_url=AsyncMock(side_effect=resolve),
            get_announcement_url=Mock(return_value="https://example.test/announcement/speaker.mp3"),
        )
        mass.create_task = lambda coro, task_name=None, **kwargs: asyncio.create_task(coro, name=task_name)
        mass.config = NS(get_player_value=Mock(return_value=False))
        self.queue_dispatch = QueueDispatch(self)

        async def stop_queue(_queue_id):
            await player.stop()

        self.queue_dispatch._handle_stop = AsyncMock(side_effect=stop_queue)
        mass.player_queues = self.queue_dispatch
        self.queue_dispatch.release_after_announcement = Mock()
        self.queue_dispatch.hold_for_announcement = Mock(return_value=False)
        host.get_active_queue = Mock(return_value=queue)
        host._get_control_target = Mock(return_value=None)
        host._get_player_with_redirect = Mock(return_value=player)
        host._wait_for_playback_state = AsyncMock()
        host._handle_play_media = AsyncMock(side_effect=self.play_media)
        host._handle_cmd_resume = AsyncMock()
        host._handle_cmd_power = AsyncMock()
        host._handle_cmd_volume_set = AsyncMock()
        host.cmd_set_members = AsyncMock()
        host.cmd_play = AsyncMock()

    def publish(self, **_kwargs):
        p = self.player
        p.current_media = p.state.current_media = p._attr_current_media
        p.playback_state = p.state.playback_state = self.queue.state = p._attr_playback_state
        title = p.current_media.title if p.current_media else "none"
        self.trace.append(f"publish {p.state.playback_state.value}: {title}")

    async def amazon_command(self, command):
        if command == "stop":
            self.stop_count += 1
            self.trace.append("older stop awaiting simulated Amazon 429 retries")
            api = AlexaAPI.__new__(AlexaAPI)
            api._login = NS(
                _refresh_session_if_expired=AsyncMock(), _oauth_lock=asyncio.Lock(), expires_in=None, stats={"api_calls": 0},
                status={"login_successful": True}, email="offline@example.test",
                close_requested=False, _headers={}, _ssl=False,
            )
            api._url = "https://example.test"

            async def post(*_args, **_kwargs):
                self.http_attempts += 1
                status = 429 if self.http_attempts <= 6 else 200
                return NS(
                    status=status, reason="Too Many Requests" if status == 429 else "OK",
                    content_type="application/json",
                    request_info=NS(method="POST", url="https://example.test/command"),
                )

            api._session = NS(closed=False, post=AsyncMock(side_effect=post))

            async def retry_sleep(seconds):
                self.retry_waits.append(seconds)
                self.old_stop_started.set()
                await self.release_old_stop.wait()

            # Use alexapy 1.40.1's real 429 processor and retry decorator. Only its
            # HTTP response and wait boundary are fake; no account or network exists.
            with (
                patch("alexapy.alexaapi.send_request", side_effect=post),
                patch("backoff._async.asyncio.sleep", side_effect=retry_sleep),
            ):
                await api._request("post", "/command", {"command": "stop"})
            self.late_stop_hit_new_music = self.player._attr_current_media is self.music
            self.trace.append("older stop accepted")
        elif command == "pause":
            self.trace.append("Amazon pause accepted")
        else:
            self.trace.append("Amazon play-audio accepted")

    async def play_media(self, _player_id, media):
        await self.player.play_media(media)

    async def announcement(self):
        # Keep the real announcement transaction and its real lock for the entire
        # prepare/dispatch/finally path; only external rendering/transport is fake.
        await self.host.play_announcement(
            "speaker", url="https://example.test/tts/goodnight.mp3", pre_announce=False,
            pre_announce_url="https://example.test/chime.mp3",
        )

    @contextmanager
    def io(self):
        with (
            controlled_acquisition(),
            patch.object(announcements_module, "asyncio", NS(sleep=AsyncMock())),
            patch("music_assistant.providers.alexa.api_request", new_callable=AsyncMock, return_value="{}"),
        ):
            yield

    async def run_race(self):
        with self.io():
            older = asyncio.create_task(self.announcement(), name="older-announcement")
            await asyncio.wait_for(self.old_stop_started.wait(), 2)
            # Models a caller abandoning the wait, not proof that HA cancels the
            # independent MA server task. The observed older holder remains active.
            self.trace.append("caller wait abandoned at simulated 8 seconds")
            newer = asyncio.create_task(
                self.queue_dispatch.request_playlist("speaker"), name="newer-playlist",
            )
            await asyncio.wait_for(self.lock.second_wait.wait(), 2)
            before_release = {
                "playlist_entered_while_older_held_lock": "playlist body entered" in self.trace,
                "queue_action_refcount": self.data.play_action_refcount,
            }
            self.release_old_stop.set()
            await asyncio.gather(older, newer)
        return {
            **before_release,
            "final_state": self.player.state.playback_state.value,
            "final_media": self.player.current_media.title if self.player.current_media else None,
            "late_stop_hit_new_music": self.late_stop_hit_new_music,
            "announcement_flag_cleared": not self.player.extra_data[ATTR_ANNOUNCEMENT_IN_PROGRESS],
            "lock_released": not self.lock.locked(),
            "refcount_restored": self.data.play_action_refcount == 0,
            "queue_owner": self.data.userid,
            "parked_position": self.queue.elapsed_time,
            "resume_position": self.queue.resume_pos,
            "queue_items": len(self.data.items),
            "stop_commands": self.stop_count,
            "fake_http_attempts": self.http_attempts,
            "retry_waits": self.retry_waits,
            "trace": self.trace,
        }

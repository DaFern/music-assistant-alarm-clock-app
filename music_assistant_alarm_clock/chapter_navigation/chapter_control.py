"""Server-owned chapter tickets and locked compare-and-seek.

No HTTP routes, credentials, device maps or progress-store writes.
Only called by authenticated QUEUES_CONTROL endpoints on the existing MA API.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import math
import secrets
import time

from .chapter_navigation import NavigationError, Snapshot, number, plan


@dataclass
class Ticket:
    owner: str
    request: str
    command: tuple
    queue_id: str
    expected: tuple
    selected: object | None
    expires: float
    retain: float
    status: str = "preparing"
    result: dict | None = None


class ChapterControl:
    TTL = 20
    RETENTION = 600
    MAX_RECORDS = 1024

    def __init__(self, host, *, clock=time.monotonic, wall=time.time):
        self.host = host
        self.clock = clock
        self.wall = wall
        self.boot_wall = wall()
        self.tickets = {}
        self.requests = {}
        self.revisions = {}
        self.observed = {}

    def note_action(self, queue_id):
        """Invalidate prepared requests when another queue command takes ownership."""
        self.revisions[queue_id] = self.revisions.get(queue_id, 0) + 1

    def observe(self, queue_id):
        """Observe ABA source/state/session/item/account changes, ignoring clock ticks."""
        data = self.host._queue_data.get(queue_id)
        player = self.host.mass.players.get_player(queue_id)
        if data is None or player is None:
            value = None
        else:
            queue = data.queue
            item = queue.current_item
            value = (id(data), data.session_id, data.userid,
                     getattr(item, "queue_item_id", None),
                     getattr(getattr(item, "media_item", None), "uri", None),
                     queue.active, queue.state, player.state.active_source,
                     player.state.playback_state)
        if queue_id in self.observed and self.observed[queue_id] != value:
            self.note_action(queue_id)
        self.observed[queue_id] = value

    def fingerprint(self, player_id, queue_id):
        self.host._check_player_permission(player_id)
        self.host._check_player_permission(queue_id)
        self.observe(queue_id)
        data = self.host._queue_data.get(queue_id)
        current = self.host.get_active_queue(player_id)
        player = self.host.mass.players.get_player(player_id)
        if (data is None or current is not data.queue or player is None
                or data.transitioning or not current.active
                or str(current.state) != "playing"
                or str(player.state.playback_state) != "playing"
                or player.extra_data.get("announcement_in_progress")):
            raise NavigationError("There is no active Music Assistant audiobook.")
        item = current.current_item
        media = getattr(item, "media_item", None)
        if (item is None or media is None or str(item.media_type) != "audiobook"
                or not data.session_id or not data.userid
                or current.current_index is None):
            raise NavigationError("The current audiobook session cannot be verified.")
        return (id(data), player_id, queue_id, item.queue_item_id, media.uri,
                data.userid, data.session_id, self.revisions.get(queue_id, 0),
                current.current_index, player.state.active_source)

    def _prune(self):
        now = self.clock()
        for token, ticket in list(self.tickets.items()):
            if ticket.retain <= now:
                self.requests.pop((ticket.owner, ticket.request), None)
                del self.tickets[token]

    def _request(self, owner, request_id, request_time, action, chapter_number):
        if (not isinstance(owner, str) or not owner
                or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256
                or isinstance(request_time, bool)
                or not isinstance(request_time, (int, float))
                or not math.isfinite(request_time)):
            raise NavigationError("The chapter request could not be verified.")
        # A verified Alexa request predating this server process cannot be
        # replayed after restart, when the in-memory dedup ledger is gone.
        if (request_time < self.boot_wall or self.wall() - request_time > 120
                or request_time > self.wall() + 5):
            raise NavigationError("The chapter request has expired.")
        if action == "number":
            return action, number(chapter_number)
        if action in ("next", "previous") and chapter_number is None:
            return action, None
        raise NavigationError("Invalid chapter command.")

    def _existing_request(self, key, command):
        old = self.requests.get(key)
        if old is None:
            return None
        ticket = self.tickets[old]
        if ticket.command != command:
            raise NavigationError("This request was already used for a different command.")
        if ticket.status == "preparing":
            raise NavigationError("This chapter request is still being prepared.")
        if ticket.status not in ("ready", "applied"):
            raise NavigationError("This chapter request cannot be repeated.")
        return {"ticket": old}

    async def prepare(self, owner, player_id, request_id, request_time,
                      action, chapter_number=None):
        command = (player_id,) + self._request(
            owner, request_id, request_time, action, chapter_number) + (request_time,)
        self._prune()
        self.host._check_player_permission(player_id)
        key = (owner, request_id)
        if old := self._existing_request(key, command):
            return old
        if len(self.tickets) >= self.MAX_RECORDS:
            raise NavigationError("Chapter control is busy. Please try later.")
        current = self.host.get_active_queue(player_id)
        if current is None:
            raise NavigationError("There is no active Music Assistant audiobook.")
        queue_id = current.queue_id
        async with self.host.mass.players.get_group_and_player_lock(queue_id):
            # Admission/dedup must be checked again after waiting for a lock.
            # There is no await between this recheck and reservation.
            self._request(owner, request_id, request_time, action, chapter_number)
            if old := self._existing_request(key, command):
                return old
            if len(self.tickets) >= self.MAX_RECORDS:
                raise NavigationError("Chapter control is busy. Please try later.")
            expected = self.fingerprint(player_id, queue_id)
            token = secrets.token_urlsafe(24)
            now = self.clock()
            ticket = Ticket(owner, request_id, command, queue_id, expected, None,
                            now + self.TTL, now + self.RETENTION)
            self.tickets[token] = ticket
            self.requests[key] = token
        try:
            # Read metadata outside the queue lock. No seek or account switch.
            async with asyncio.timeout(5):
                media = await self.host.mass.music.get_item_by_uri(expected[4])
            async with self.host.mass.players.get_group_and_player_lock(queue_id):
                if (self.clock() >= ticket.expires
                        or self.fingerprint(player_id, queue_id) != expected):
                    raise NavigationError("Playback changed while preparing the chapter.")
                data = self.host._queue_data[queue_id]
                chapters = tuple({
                    "name": row.name, "start": row.start, "end": row.end,
                } for row in media.metadata.chapters)
                duration = media.duration
                # Provider durations may be floored while the final endpoint
                # retains fractions. Match the existing normalization policy.
                if (isinstance(duration, int) and not isinstance(duration, bool)
                        and chapters and isinstance(chapters[-1]["end"], (int, float))
                        and duration < chapters[-1]["end"] < duration + 1):
                    duration = chapters[-1]["end"]
                if str(media.media_type) != "audiobook" or media.uri != expected[4]:
                    raise NavigationError("The audiobook metadata changed.")
                snap = Snapshot(
                    player_id=player_id, queue_id=queue_id,
                    queue_item_id=expected[3], media_uri=expected[4],
                    account_id=data.userid, authorized_account_id=data.userid,
                    generation=str(expected[7]), state="playing", active=True,
                    media_type="audiobook", position=data.queue.corrected_elapsed_time,
                    duration=duration, chapters=chapters,
                )
                ticket.selected = plan(snap, command[1], command[2])
                ticket.status = "ready"
                return {"ticket": token}
        except BaseException:
            ticket.status = "rejected"
            raise

    def validate_at_mutation(self, ticket):
        """Synchronous final CAS, called INSIDE seek immediately before mutation."""
        self._request(ticket.owner, ticket.request, ticket.command[3],
                      ticket.command[1], ticket.command[2])
        if (self.clock() >= ticket.expires or ticket.status != "attempted"
                or self.fingerprint(ticket.command[0], ticket.queue_id) != ticket.expected):
            raise NavigationError("Playback changed. The chapter was not changed.")

    async def commit(self, owner, token, request_id):
        """Host endpoint already holds the ordinary queue playback lock."""
        self._prune()
        ticket = self.tickets.get(token)
        if ticket is None or ticket.owner != owner or ticket.request != request_id:
            raise NavigationError("The chapter request is invalid or expired.")
        self.host._check_player_permission(ticket.command[0])
        self.host._check_player_permission(ticket.queue_id)
        if ticket.status == "applied":
            return dict(ticket.result, status="duplicate")
        if ticket.status != "ready" or self.clock() >= ticket.expires:
            if ticket.status == "ready":
                ticket.status = "expired"
            raise NavigationError("The chapter request has expired or was already attempted.")
        ticket.status = "attempted"  # consume BEFORE any potentially uncertain await
        try:
            selected = ticket.selected
            # _seek_unlocked revalidates after all lock waits, at the point of
            # elapsed-position mutation, and disables next-item error fallback.
            await self.host._seek_unlocked(ticket.queue_id, selected.position,
                                           chapter_ticket=ticket)
            ticket.result = {"status": "applied",
                             "chapter_number": selected.chapter.number,
                             "position": selected.position}
            ticket.status = "applied"
            return ticket.result
        except BaseException:
            ticket.status = "uncertain"  # never blind retry, even on cancellation
            raise

    def queue_for_ticket(self, owner, token, request_id):
        """Untrusted lookup only selects the lock; permissions/CAS run inside it."""
        ticket = self.tickets.get(token)
        if ticket is None or ticket.owner != owner or ticket.request != request_id:
            raise NavigationError("The chapter request is invalid or expired.")
        return ticket.queue_id

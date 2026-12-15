# Alexa handoff race — `.18` release recipe

Prepared against the reconstructed cumulative **`2.10.14-alarmclock.17`**
package for app commit `b5bbb9ea83f978a5476e07377b96dde8dbb14826`.
The original preparation added only this directory and `tests/alexa_handoff/`.
The owner subsequently approved `.18` wiring, commit/push and deployment.
`install_alexa_handoff.py` now applies the same reviewed transform after `.17`
in Docker, with exact input/output/preservation checks and a read-back build
proof at `/opt/alexa-handoff/BUILD_PROOF.json`. Earlier recipes, the immutable
base, dependencies, frontend, and CI workflow remain frozen. Native tests run
through existing integration discovery on amd64 and arm64. Recipe fixtures
reverse only checksum-verified installed output, without a host-cache dependency.

## Incident evidence and limits

On 14 December, the bedtime automation that began at 20:37 paused the audiobook
at **21:20:00** for its goodnight/music handoff. The recorded item at that pause
was an audiobook, not a playlist track. MA then logged repeated Amazon
`Too Many Requests` retries and two **30-second playback-lock timeouts that
explicitly proceeded without the lock**. Playlist requests and play/idle
transitions followed. The owner confirmed that the child found no music, the UI
was paused and he manually pressed Play at about 21:24.

The existing script gives its optional goodnight clip eight seconds and can stop
waiting/cancel that HA script. That is **not proof of cancellation of the separate
MA server operation**. The automation trace/logbook and MA logs identify the
timing hazard, but do not provide a complete command-by-command authenticated
physical Echo trace. Alexa Media Player discovery was also failing, so its
persistently Idle state was not treated as fresh physical evidence.

This work reproduces a concrete **lost-playlist race**, not every branch of the
incident or its exact final Paused UI state.

## Controlled original/candidate comparison

The same fixture runs:

- The real `PlayerController` playback lock and permission wrapper.
- The real queue-action lock/refcount decorator.
- Real fallback announcement registration, prepare, dispatch, restoration,
  `.16` exact-object completion and renderer cleanup.
- Real Alexa-provider Stop and play-media implementations.
- alexapy **1.30.0**'s real `_request` retry decorator and HTTP-429 processor.

Only external transport, rendering, media resolution and wait boundaries are
fake. Six fake HTTP 429 responses precede a fake 200 response. The real retry
decorator produces **1, 2, 4, 8, 16 and 32 second intervals** in the seeded
counterexample; those waits are event-gated, not slept in real time. The original
lock's 5+25-second expiry and candidate's longer waiting boundary are controlled
deterministically around a real asyncio mutex.

A separate regression uses actual `asyncio.timeout(0)` cancellation to verify
that the typed busy failure leaves the holder's lock intact. The eight-second
caller-abandonment marker in the fixture models the identified risk; it does
not emulate or claim to validate the complete HA/client cancellation protocol.

| Observation | Unchanged `.17` | Candidate |
| --- | --- | --- |
| Playlist body enters while old announcement owns lock | Yes | No |
| Delayed old Stop hits accepted new playlist | Yes | No |
| Final fake player state/media | Idle / none | Playing / new playlist |
| Original Stop operations | 1 | 1 |
| Fake HTTP attempts | 7 | 7 |
| Queue owner/items/parked and resume positions | Retained | Retained |
| Live device commands | 0 | 0 |

The candidate does not synthesize Playing to pass this comparison: the unchanged
Alexa play-media method publishes it only after its fake dispatch succeeds.
Failing dispatch, expired waits and cancelled waiters have separate regressions.

## Smallest candidate change

Only **`controllers/players/controller.py`** changes:

1. A constant sets a **120-second total acquisition budget** for native Alexa
   playback locks, retaining the initial five-second slow-acquire diagnostic.
2. `PlayerController.get_player_lock` keeps re-entrancy and actual ownership
   tracking. A native Alexa playback waiter must acquire the mutex, or return an
   actionable typed busy error without entering the command body.
3. A player that becomes Alexa during an ordinary wait cannot inherit the old
   unlocked fallback. A waiter that began strict does not downgrade after player
   removal/replacement.
4. All other providers and non-playback purposes keep their existing 30-second
   responsiveness fallback. Volume and different players remain independent.

No new background tasks, device commands, retries, pause/resume logic, network
endpoints or dependencies are added. The old announcement is **not cancelled or
preempted** to make way for the playlist: it retains ownership through cleanup
and restoration. A cancelled waiter does not cancel or release the holder.

**Behavioral tradeoff:** native Alexa Play/Pause/Stop requests can now wait up to
120 seconds for an older playback operation, rather than being executed unsafely
after 30 seconds. If the holder still does not finish, the request fails busy;
it does not claim success or run without ownership. This is a safety/ordering
fix, not a promise that music can start during an extended Amazon outage.

No blanket automatic Resume is added. The test for an explicit user Pause after
handoff uses the unchanged Alexa Pause implementation and verifies that it
remains paused. Native button/voice interaction, server/client timeouts and
physical playback still require separate acceptance.

## Preservation

The before/after source hash and 21 preserved module hashes are pinned in
`manifest.json`. Exactly **one existing method body** changes; the controller's
other **153 methods are AST-identical**. There are no new runtime modules.
All **1,666 other package files** stay byte-identical.

This preserves `.17` flow-state/authentication-error handling, `.16` announcement
cleanup, Echo identity/freshness/generation/recovery checks, queue/profile
permissions, Plex verification, chapter positions, history, Autoplay, alarm
behavior and the frontend. The bedtime scripts and their safety/ownership checks
were read only; their timeouts and retry conditions were not loosened.

## Validation

**26 focused tests passed**, including:

- The real old-announcement/new-playlist overlap counterexample.
- alexapy 429 retry handling, cancellation of a waiter and of the real server task.
- Waiting through restoration of previously playing content.
- No queue action, chapter ticket or fake dispatch on a busy failure.
- Permission denial, explicit Pause, failed new dispatch and independent volume/players.
- Re-entrancy, exceptions, real asyncio deadline cancellation, parent-lock cleanup,
  provider replacement/removal and preserved non-Alexa behavior.
- Source/output/preservation hashes, no-write preflight, duplicate apply, links and
  unsafe recipe paths.

Existing local selections also passed:

| Selection | Executions | Expected skips |
| --- | ---: | ---: |
| Upstream player/queue/history/stream pytest selection | 543 | 0 |
| `.17` stream-state/provenance | 42 | 0 |
| Announcement runtime/installer | 22 | 0 |
| Chapter navigation | 93 | 0 |
| Alexa offset/recovery | 26 | 0 |
| Sleep-aware replay with native source check enabled | 6 | 0 |
| Profile/recipe | 22 | 0 |
| Integration discovery | 120 | 0 |
| Alarm selection | 466 | 5 historical |

Together with the 26 focused tests: **1,366 test executions, 1,361 passed, five
expected skips and no failures**. These are **selection executions, not distinct
tests**: integration discovery repeats stream-state and announcement tests.
Outbound socket connections were blocked with zero test-phase attempts. Focused
new-file lint and packaged player-controller lint both passed; the original and
candidate controller each have zero diagnostics.

## Files and replay

Evidence, pre-edit backup, review diff, counterexamples, lint and regression
results are under `/data/v2/cache/opencode/ma-alexa-handoff-20261214/`.
The reviewed diff has SHA-256
`829972d0e6f1fe684878eb77526110ebdf8aa7eba6705e97603bc481057810b0`.

Python **3.14** is required:

```text
python -B music_assistant_alarm_clock/alexa_handoff/prepare.py <disposable-package>
python -B music_assistant_alarm_clock/alexa_handoff/prepare.py <disposable-package> --apply
```

Preview checks complete input/output hashes, preserved modules, unique exact
anchors and Python syntax without writes. The apply CLI only accepts non-linked
packages in `/data/v2/cache/opencode`; it is not a live installer. A duplicate
application or any source/preserved-file drift is refused.

Set `MA_HANDOFF_BASELINE` for the recipe fixtures and select original/candidate
packages with `PYTHONPATH`. `tests/alexa_handoff/reproduce.py` runs the same
seeded counterexample in each environment. The existing
`tests/stream_state/run_offline.py` can run the connection-blocked selection.

## Release and acceptance boundary

Commit/push and one app update were approved after review of the 120-second
strict-failure policy. Exact-commit native image CI must pass before publication
and a fresh app-only backup must precede deployment. Track actual outcomes in
issue #3; this recipe does not claim CI/deployment has already completed.
No live playback test, script edit or credential/permission change is included.
This does not establish the exact physical cause of the incident's Paused state
or repair Amazon throttling/expired authorizations.

# Stream-state fix — `.17` release

Prepared against the cumulative **`2.10.14-alarmclock.16`** package from app
commit `0253e2a0ac28f27919792f182ae851700d846041`. This directory and
`tests/stream_state/` began as isolated candidate files. The owner subsequently
approved `.17` wiring, commit/push, native validation and app-only deployment.
The `.17` Dockerfile applies this overlay after all `.16` layers through
`install_stream_state.py`, without Git, dependency changes or runtime downloads.

## Evidence and scope

On 14 December, HA reported MA Playing `Supermarket Flowers` while Alexa Media
Player reported the Echo Idle; neither was muted. MA logs recorded lost-flow
restarts overnight, Plex profile-authorization failures, skipped items and a
finished queue flow at 01:08. These establish a state mismatch and stream/source
failures, not a complete authenticated trace of the physical Echo's silence.

The exact frozen `.16` source reproduced two concrete mechanisms offline:

1. `_request_streamdetails` swallowed Plex `LoginFailed` as a generic provider
   error. Its caller converted the absence of stream details to
   `MediaNotFoundError`; `load_next_queue_item` marked the item unavailable and
   could exhaust the queue.
2. A finished flow's idle waiter eventually gave up while Alexa's poll rejected
   or lacked matching observations. The provider and queue stayed Playing.

The same controlled fixture, with a 48-second parked position, reported:

| Observation | Unchanged `.16` | Candidate |
| --- | --- | --- |
| Unconfirmed flow after delivery/grace ends | Playing | Idle |
| Sign-in failure | QueueEmpty, item unavailable | Retryable error, item available |
| Queue item count / owner / parked and resume position | Retained | Retained |
| Queue marked ended | No | No |
| Device commands | 0 | 0 |

## Candidate design

- The stream-detail resolver retains sign-in failures until all **already
  eligible** candidates have been tried. A successful eligible alternative still
  wins; existing rate-limit priority remains. If none succeeds, authentication is
  surfaced as `ResourceTemporarilyUnavailable` with its original actionable
  message and cause, rather than falsely declaring the media missing.
- Existing provider/profile eligibility, Plex identity/token verification and
  candidate ordering are untouched. A genuine missing item retains its existing
  unavailable/skip behavior. Existing foreground temporary-error handling is
  reused; this does not add background retries or sign in automatically.
- Alexa's existing observation-only poll remains protected by the frozen
  stream/session identity, freshness, generation, duplicate and recovery guards.
  An accepted matching observation resets the missing-delivery lease.
- Only after no matching observation is accepted does a separate local check
  consider a direct, active MA flow. It requires the exact current session, player
  object, URL, raw media object, generation and producer log. Groups, foreign
  sources, announcements and in-flight actions are excluded.
- Any registered response for the session protects it, including reconnects.
  Missing transport-registry evidence and unbounded live/invalid durations do
  **not** count as proof of a failed flow.
- With no active response, the check waits **at least 45 seconds**, plus any
  remaining generated stream-time beyond the player's elapsed clock. Partial
  logs use a conservative full-item duration, allowing extra time for slow
  playback; unknown bounds are left alone. Reconnects, replacement sessions,
  media/log replacements and backwards clock corrections reset the lease.
- When the lease expires, only MA's unconfirmed session/state is withdrawn.
  Pending observations are invalidated, and existing session-scoped local audio
  cleanup is used. There is **no device Stop, Pause, Resume or play request** in
  this reconciliation path, and no new network endpoint or polling frequency.
- A runtime-only fault marker prevents this inferred Idle from being treated as
  a natural track/queue completion: no played credit, bookmark advancement,
  end-of-queue marking, automatic refill or resume. Items, ordering, owner,
  profile, parked position and resume position remain. An explicit subsequent
  play resets the marker.

This is a **lease-based withdrawal of optimistic MA state, not proof that native
Echo audio stopped**. Its buffer allowance uses the available server log and
player clock; an unreported device pause cannot be physically verified offline.
Fresh matching Echo observations and active delivery take priority. Unknown
live durations deliberately remain unresolved rather than guessing.

## Changed package surface

`manifest.json` pins every before/after hash:

- `providers/alexa/__init__.py`: observation-poll integration.
- `providers/alexa/flow_state.py`: one new local lease/reconciliation helper.
- `controllers/streams/audio.py`: retain actionable authentication failures.
- `controllers/player_queues/state.py`: runtime-only fault marker.
- `controllers/player_queues/controller.py`: reset marker on a new explicit load.
- `controllers/player_queues/playback_tracker.py`: publish inferred Idle without
  completion/history/autoplay side effects.

Only four existing method bodies change; every other existing method is
AST-identical. **1,661 other package files remain byte-identical**, including the
`.16` announcement lifecycle, Echo observation guards, transport controller,
queue resolver/loader, profile permissions and Plex authentication code.

## Local validation

**37 focused regressions** cover classification, preserved availability, EOF,
initial failure, partial audio, buffering, slowed books, valid/mismatched reports,
pause, reconnect, ownership/generation races, live/invalid bounds, parked/history
state, retired-session recovery, explicit retry, serialization and recipe guards.

Existing selections also passed:

| Selection | Executions | Expected skips |
| --- | ---: | ---: |
| Existing chapter navigation | 93 | 0 |
| Alexa offset/recovery | 26 | 0 |
| Sleep-aware installer/replay | 6 | 1 native-image-only |
| Playback-profile/recipe | 22 | 0 |
| Announcement runtime/installer | 22 | 0 |
| Integration selection | 78 | 0 |
| Alarm selection | 466 | 5 historical |
| Player, queue/history and stream pytest selection | 543 | 0 |

Total: **1,293 test executions, 1,287 passed, six expected skips, no failures**.
These are selection executions, **not unique tests**: the integration discovery
also executes the 22 announcement cases listed separately. Outbound socket
connections were blocked; no test-phase connection attempts occurred. Focused
new-file lint passed; candidate source has zero new diagnostics compared with
14 unchanged diagnostics in the frozen packaged baseline.

Evidence, backups, reproducible counterexamples, review diff, lint results and
method/file preservation proof are under:
`/data/v2/cache/opencode/ma-stream-state-20261214/`.

For a disposable `.16` package, Python **3.14** is required:

```text
python -B music_assistant_alarm_clock/stream_state/prepare.py <package>
python -B music_assistant_alarm_clock/stream_state/prepare.py <package> --apply
```

Preview checks all source, helper and output hashes, unique edits, preserved
modules and Python syntax before writing anything. The CLI accepts only
non-linked packages in `/data/v2/cache/opencode`; it is **not a live installer**.
Duplicate application, drift, injected helpers, links, unsafe paths and changed
preserved modules are rejected. Use `MA_STREAM_STATE_BASELINE` for recipe tests,
and `tests/stream_state/run_offline.py` for connection-blocked execution.
`tests/stream_state/reproduce.py` runs identical fixtures on original/candidate
packages selected through `PYTHONPATH`.

## Still pending

The preparation totals above precede release wiring. Five additional strict
provenance/installer checks now run through the unchanged native integration
discovery, alongside the original 37 cases. The installed-image verifier checks
all six final module hashes and preserved modules, build proof and each prior
overlay's exact before/after link. The recipe tests reconstruct verified `.16`
fixtures from the installed `.17` package when no local baseline is supplied.

Exact-commit native amd64/arm64 success gates publication to `main`; a fresh
app-only backup gates the approved existing-app update/restart. Deployment and
physical acceptance must be verified separately. No credential, queue, script,
permission, frontend, Kiosk or Core changes are authorized by this release.

Expired Plex credentials still require the owner to reauthorize the appropriate
Plex Home profile through the normal UI. This candidate does not repair credentials
or reset items already marked unavailable. The exact affected source/profile and
physical Echo acceptance need separate live confirmation; do not infer them from
an unrelated source's authorization warning.

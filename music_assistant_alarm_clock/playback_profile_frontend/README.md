# Playback-library build (server issue #1)

This is a reviewed-source patch against upstream frontend `2.17.297.post4`,
not a frontend upgrade or a new frontend fork. `manifest.json` pins the source
commit, every source-file checksum, patch, original/resulting files and frozen build inputs. The candidate
wheel has a local version suffix so it cannot be confused with the upstream wheel.

Use a **disposable** extracted copy of the pinned upstream source:

```sh
python build.py /path/to/frontend-source --apply
python build.py /path/to/frontend-source --test
python build.py /path/to/frontend-source --build --output /path/to/local-artifacts
```

For the frozen `.14` recipe, add `--diagnostics` to each invocation above.
For the `.15` production recipe, use `build_readiness.py` instead of `build.py`,
without `--diagnostics`. The original builder remains frozen for `.13`/`.14`
replays and is called by the `.15` builder before the readiness layer.

Use Python with setuptools installed and Node compatible with the pinned frontend.
The recipe uses exactly pnpm 11.8.0 and the existing frozen lockfile; no dependency
upgrade is included. The upstream Vite build downloads its Roboto fonts, so it
requires network access. `BUILD_PROOF.json` records the actual local wheel checksum
and Node version; this is reproducible **source/build input**, not a claim of
byte-identical builds across Node/platform/font-server differences.

The shared player label reads `player_queues/playback_profile` for the selected
queue. It does not infer ownership from the signed-in viewer. Both player views
share the same authorized state; player/viewer/source changes, reconnects, denied
reads and stale responses invalidate old names. Generic queue events contain no
names or account identifiers. A 30-second refresh also catches renamed accounts.

Names follow existing account visibility permissions. Other viewers get `Private`;
confirmed anonymous playback gets `Shared`; old unattributed queues get `Unknown`;
external playback gets `External`; empty queues get `None`.

`../install_playback_profile.py` and `../playback_profile.json` stage the matching
server changes on the exact cumulative `.12` package. They intentionally preserve
the packaged chapter, Alexa and alarm additions absent from the server checkout.
The installer validates every input/output hash before writing any module.

## Release boundary

The Dockerfile builds this wheel in a separate pinned Node/Python stage,
then installs only the verified wheel into the unchanged MA runtime, after the
guarded server overlay. The temporary offline uv installer is removed; no runtime
dependency resolution, Node installation or startup download is performed.
The existing amd64/arm64 workflow passes `PLAYBACK_FRONTEND_TESTS=1` and verifies
all installed source/asset hashes plus the behavioral regressions in the actual
image. Supervisor builds use the same frozen inputs without rerunning the full
frontend test suite. No issue #2 stable/security upgrade is included.

Publication and updating/restarting the existing app still require approval and
verified native build evidence plus a fresh app backup. No HA Core restart is
needed. The upstream frontend dependency pin remains unchanged; this is a local
replacement of that exact frontend, not an unrelated upgrade.

Physical Android/speaker acceptance is not established by unit tests or a local
bundle. Speaker transfer still needs its separate ownership investigation:
`transfer_queue` copies items/settings but does not assign the source `userid`.
That pre-existing behavior is not repaired by this queue-addition change.

## Unknown-label diagnostic layer (`.14`)

Megan's confirmed display name is already valid. A username fallback does not
explain or fix this report. The `.13` frontend maps server `unknown`, request
failure and an unresolved read to the same visible label; its normal app logs do
not establish which occurred in the affected session.

`diagnostics.patch` is a separate, reviewed overlay on the frozen `.13` sources.
The frozen `.14` build path passes `--diagnostics`. The `.15` wrapper retains
that exact replay before applying readiness. `build.py` verifies/applies the `.13` patch followed by the diagnostic
layer, verifies all resulting sources, and builds the distinct
`2.17.297.post4+alarmclock.profile1.diag1` wheel. The effective manifest and both
patch hashes travel with the build proof; the installer uses that effective
manifest rather than silently installing the old `.13` wheel.

The frozen upstream source/lockfile and `.13` patch, server code, account visibility
permissions and playback behavior stay unchanged. `diagnostics.json` pins the
exact `.13` source recipe, reviewed builder, and every diagnostic input/output.
`prepare_diagnostics.py` refuses drift and applies only to disposable frontend
sources; its default is a non-mutating check.

After preparing the usual `.13` source with `build.py --apply`:

```sh
python prepare_diagnostics.py /path/to/disposable-frontend
python prepare_diagnostics.py /path/to/disposable-frontend --apply
python prepare_diagnostics.py /path/to/disposable-frontend --verify-only
# Run the frozen frontend's Vitest, vue-tsc and ESLint tools in that source.
```

The label text and accessible name remain unchanged. Its diagnostic title and
`data-library-diagnostic` expose only locally generated categories:

| Code | Meaning |
| --- | --- |
| `server_named` | Successful authorized named result |
| `server_unknown` | Successful response reporting unknown; **not proof** of missing attribution |
| `lookup_failed` | The request rejected; this alone does not distinguish auth/command/transport errors |
| `invalid_response` | The response did not match the profile contract |
| `loading` | Request pending |
| `not_ready`, `disconnected`, `no_queue`, `inactive_queue` | No lookup was made because a prerequisite was absent |
| `empty_queue`, `external_source` | Local empty/external source fallback |
| `server_private`, `server_shared`, `server_external`, `server_empty` | Other valid server outcomes |

New `[playback-library]` browser debug messages contain only fixed categories:
never names, queue/account IDs, arbitrary error details or response objects.
Repeated identical outcomes are deduplicated; obsolete responses/rejections
cannot overwrite or log the current context. This does not change the upstream
API client's separate existing console logging. No new server logging or
telemetry endpoint is introduced. An actual authenticated browser capture is
still needed to diagnose the live queue; fixture results do not prove its cause.

Regressions cover Megan's valid display name through the actual frontend command
layer, successful unknown versus rejected lookup, malformed payloads, prerequisites,
privacy, repeated refreshes and late results. Reconstructed `.13` runtime fixtures additionally
check the registered command/JSON contract, unknown attribution, unavailable owner
and an account-lookup exception without changing the queue.

The owner approved `.14` release wiring, commit/push and Music Assistant-only
deployment/restart after the separate preparation. Exact native amd64/arm64 CI
and a fresh app backup remain mandatory deployment gates. Source preparation
and a local build alone do not prove deployment, the live fault's cause, or a fix.

## Readiness fix (`.15`)

The owner captured `Library: Unknown — not_ready` on `.14`. The composable
incorrectly used `store.apiInitialized`, which defaults to `false` and is never
set by the application. The real lifecycle is `api.state`, and `App.vue` sets
`ConnectionState.INITIALIZED` after initial state synchronization. This prevented
the authorized profile read and event/poll subscriptions from ever starting.
The old unit and command-layer tests forced the obsolete flag to `true`, hiding
this wiring error.

`readiness.patch` changes only the composable, three test files and wheel version. It uses
the real API readiness state for reads, reactive invalidation and subscription
lifecycle; the independent transport guard remains. It does not change server
attribution, visibility permissions, labels, stored data, queues or playback.
Tests now leave the old store flag false; command-layer regressions use the
actual store/API, including startup, every non-ready state, reconnect, session
changes, stale responses, event/poll refresh and final-consumer cleanup.
The chapter-display test's incomplete API mock also declares the uninitialized
state, without changing its chapter assertions or any production chapter code.

`readiness.json` pins the frozen `.14` recipe and candidate input/output hashes.
On a disposable, verified `.14` source tree, use:

```sh
python prepare_readiness.py /path/to/disposable-frontend
python prepare_readiness.py /path/to/disposable-frontend --apply
python prepare_readiness.py /path/to/disposable-frontend --verify-only
# Run the pinned frontend's Vitest, vue-tsc, ESLint and Prettier tools there.
```

The helper defaults to a non-mutating check and never builds or deploys anything.
The approved `.15` Dockerfile uses the separate `build_readiness.py` builder,
which replays the frozen `.13`/`.14` recipe, then the guarded readiness layer,
and builds `2.17.297.post4+alarmclock.profile1.diag1.ready1`. Its effective
manifest, three patch hashes, wheel/version and asset hashes travel with the
proof and are checked during installation and native-image verification.
`build.py`, both older patches and all server/runtime overlays remain unchanged.

All 3,243 frontend tests passed locally, including 14 added lifecycle cases;
65 focused label/chapter tests and 12 installer/recipe checks also passed.
No assertions or timeouts were relaxed. Exact-commit native amd64/arm64 builds,
installed-image regressions and a fresh app-only backup gate deployment.
Successful tests establish the readiness repair, not the affected live server's
next profile response or physical-device acceptance.

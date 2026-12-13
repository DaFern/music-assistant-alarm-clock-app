# Fallback-announcement state fix — `.16`

## Incident and scope

On 2026-12-13, Lottie's Speaker showed `Beauty and the Beast` at about 31 hours
elapsed for a correctly recorded 199-second track. MA's position anchor was still
2026-12-11 22:26 UTC. HA history associated the later transition to Playing with
the 2026-12-12 22:25 bedtime automation; MA logged a TTS announcement immediately
before it. Alexa Media Player reported subsequent Amazon Music playback and Idle
at 23:17. This identifies stale MA state, not a track whose duration is 31 hours.
Alexa discovery polling errors were also present; they do not by themselves prove
which individual feedback report was missing or rejected.

A regression against the reconstructed, unchanged `.15` server reproduced a
concrete failure path: a fallback clip on an idle Alexa player ends its lifecycle,
but the optimistic Playing state remains. Queue reconciliation then retains the
old track/time while its elapsed clock extrapolates. This reproduces the observed
mechanism; it is not a captured authenticated trace of every branch of the incident.

The source here is based on the packaged `.15` modules, including the existing
verified-stop and lost-flow layers, **not** the older Alexa provider in the server
checkout. No live instance, script, automation, device, queue or setting was changed.

## Candidate

`announcement-state.patch` changes exactly three Python modules:

- The player model adds an optional, no-op fallback-completion callback.
- The announcement controller calls it after playback restoration and after
  clearing announcement suppression, with renderer cleanup still guaranteed.
- The Alexa implementation withdraws temporary state only while its raw media
  is the **same announcement object**. A resumed stream, newer content or even a
  different clip with the same URL is untouched. Cleanup sends no Stop/Resume/API
  request. Its report generation is advanced so late observations cannot revive
  the expired clip's state.

This is a cleanup of MA's own transient announcement state, **not** a claim that
other/native audio on the physical Echo has stopped. It does not force the Echo
idle or stop Amazon Music. The existing matching-stream, freshness, generation,
announcement and recovery guards in `echo_state.py` remain byte-identical.
No elapsed-time clamp, ownership change, queue clear, bookmark/history operation,
autoplay change, fallback retry or library-label change is introduced.

The callback is scoped to the direct fallback player; this candidate does not
add a new announcement feature or redesign linked-protocol/group routing.

## Local preparation and tests

Use Python 3.14 and a **disposable** copy of the reconstructed `.15`
`music_assistant` package:

```sh
python prepare.py /path/to/disposable/music_assistant
python prepare.py /path/to/disposable/music_assistant --apply
python prepare.py /path/to/disposable/music_assistant --verify-only
```

The default is a non-mutating preview. The manifest checks exact input/output
hashes, patch integrity, source scope and preserved feedback/profile modules.
It never builds or deploys an app. The approved `.16` Dockerfile instead uses
`../install_announcement_state.py` as a final guarded server-overlay step after
all `.15` overlays. That installer translates the checksum-verified diff into
unique exact-text replacements, validates every source/output before writing,
and needs no Git executable or runtime dependency resolution. Its source manifest
is recorded at `/opt/announcement-state/BUILD_PROOF.json` in the image and checked
by the existing native installed-source verifier.

`tests/announcement_state/test_announcement_runtime.py` uses the actual packaged fallback,
restore, Alexa dispatch/cleanup and queue-state reconciliation methods with fake
device/network/render I/O and controlled wait boundaries. It covers idle/paused
queues, resumed/new content, same-URL different objects, cancellation, dispatch
errors, native/group paths, repeated cleanup, late observations and renderer
cleanup. Queue owner, items and parked position remain intact.

The old-code regression failed with Playing rather than Idle after completion.
The controlled counter comparison reproduced **111,648 seconds** on unchanged
code for a 199-second track with a stored 48-second position. The candidate
reported Idle and kept the parked position at **48 seconds**, without a device
Stop command in either run.
The candidate passed 14 focused cases and 297 existing player/announcement-resume
tests. Socket operations were blocked during validation; an import-time urllib3
IPv6 capability probe was blocked separately, with no test network attempts.
These are local mocked-I/O/reconstructed-runtime checks, **not** new native-image
CI or physical Echo acceptance.

The fresh guarded replay passed, changing exactly three modules and leaving
1,663 other package files byte-identical. Existing Alexa methods, queue logic and
all model methods are AST-identical apart from the new callbacks; the only
existing method changed is `_run_announcement`.

The local validation total was **973 tests collected: 967 passed and six
expected historical/native-image-only skips**, with no failures. This includes
the 14 runtime cases and three recipe checks, 297 player/announcement tests, 93
chapter, 26 Alexa, six sleep/replay, 22 profile/recipe, 56 integration and 456
alarm checks. Existing assertions and timeouts were not weakened. Focused lint
passed; the three candidate modules introduced no diagnostics beyond the one
unchanged baseline lint diagnostic.

The owner subsequently approved `.16` release wiring, commit/push and deployment.
The unchanged CI workflow discovers the announcement runtime and build-installer
guards through `tests/integration/test_announcement_state.py`. The native verifier
checks all three installed source hashes and their recorded provenance, alongside
the unchanged profile and frontend proofs. Exact-commit native amd64/arm64 success,
a fresh app-only backup and separately verified Music Assistant-only activation
remain mandatory gates; unit tests alone do not establish deployment or live
physical Echo acceptance.

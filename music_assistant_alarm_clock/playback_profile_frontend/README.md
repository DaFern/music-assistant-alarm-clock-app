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

The `.13` Dockerfile builds this wheel in a separate pinned Node/Python stage,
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

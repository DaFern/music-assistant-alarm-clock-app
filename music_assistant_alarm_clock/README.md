# Music Assistant — 2.11.1

## 2.11.1-alarmclock.27 — Explicit labels in the queue

The fullscreen queue now shows the same **Explicit** chip as the library
and playlists beside flagged tracks in Previously Played, Now Playing and
Up Next. The chip stays visible when a long title scrolls.
Updating Music Assistant interrupts playback.

## 2.11.1-alarmclock.26 — Library Guard and Plexamp queues

**Library Guard is off by default, including on upgrades from `.25`. Anyone
who can reach an eligible Plex Connect receiver can see and control its
active Plex queue, including private music, even if Trusted speaker is off.**
Starting private music still requires authentication.

To restrict shared controls, an administrator can enable **Player Queues →
Playback → Library Guard**. Leave **Trusted speaker** off for receivers that
require authenticated controls. Enable it on individual ungrouped speakers
to keep stock Plexamp controls, then start a fresh authenticated handoff.
Shared skips can reach new Autoplay tracks only after Plex confirms them.

Across clients, ordinary queue additions use the requester's permissions
and attribution by default. Library Guard requires a source available to
both the requester and the playback profile. The queue owner still supplies
dynamic refills. Family Guard and parental restrictions apply in both modes.
Updating Music Assistant interrupts playback.

## 2.11.1-alarmclock.25 — Shared Plexamp controls

**Off by default. Anyone who can reach an opted-in Plex Connect receiver
can see the current title, Plex server and track identifiers, progress and
playback state, even for private music.** They can pause, resume, stop,
seek within a track and skip through authorised neighbours in the queue.
Repeated skips can reveal more titles.

For one ungrouped speaker, an administrator can enable **Trusted speaker —
allow shared playback controls** in its Plex Connect settings, save and
start a fresh authenticated handoff from Plexamp. This grants no library
access or queue editing rights. Switch it off and save to withdraw access
immediately. Updating Music Assistant interrupts playback.

## 2.11.1-alarmclock.24 — MA Family TV speakers

With MA Family for Android TV 1.0.0-ferny.17 or later, the built-in TV
speaker is visible for grouping by default. Music Assistant remembers the
speaker after pairing, including your choice to hide it in player settings.
Phone players stay private. Updating Music Assistant interrupts playback.

## 2.11.1-alarmclock.23 — MA Family TV sign-in

In the updated MA Family Android TV app, connect directly to Music Assistant
and choose **Sign in with your phone**. Scan the QR code with a phone on the
same network, sign in with Home Assistant and check the account shown.
Approve only if the six-digit number matches the one on your TV.

The code expires after three minutes. Only the TV connection that requested
it can collect the session, once. Updating Music Assistant restarts the app
and interrupts playback.

## 2.11.1-alarmclock.22 — Plexamp Now Playing diagnostic

For two minutes after a verified private playback request, Plex Connect checks
whether follow-up requests return a test cookie, reuse the connection or carry
an Authorization header. The diagnostic logs only the command and these flags,
up to 24 entries per listener. The cookie grants no access.

This release investigates missing Now Playing details and controls in Plexamp.
Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.21 — Player button order

In the compact player, **E** now sits immediately to the left of **Family Guard**.
In the expanded player, the left-hand group is **♡ · E · Family Guard**.
Shuffle and Repeat still appear on wider screens.

## 2.11.1-alarmclock.20 — Mark a recording as clean

Tap the red **E** on an automatically flagged song in the player or a track
list and confirm **Mark as clean for everyone**. The Explicit label disappears
and Family Guard allows that recording across the household, including in
automatic mixes. This overrides provider tags, titles, versions and lyrics.
The choice survives restarts and library refreshes with the same source IDs.

Tap the green **E** to restore automatic detection. Guarded players you
control will skip the recording if it's still flagged. This requires library
read/write and queue control. Provider metadata and access restrictions stay
in effect. Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.19 — Explicit labels and track-list controls

A red-orange **Explicit** label now appears beside flagged titles in the
mini player, fullscreen player, library, albums and playlists. Tap the
outlined **E** beside the heart to mark a recording without playing it.
Tap a manually marked red **E** to undo. Automatically detected flags
are read-only.

Marks apply across the household. Family Guard skips newly marked tracks
on guarded players you control. Updating restarts Music Assistant and
interrupts playback.

## 2.11.1-alarmclock.18 — Compact mobile footer

The five footer buttons share the width evenly. On screens up to 480px wide,
the icons and side padding are smaller while the tap targets stay full height.
**Group** stays between Discover and the speaker and is greyed out when
grouping is unavailable. Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.17 — Mobile group controls

On mobile, tap **Group** between **Discover** and the selected speaker to
manage group members. The badge shows the player count. The button appears
when the selected player supports grouping and replaces the one beside Play
in the minimised player. Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.16 — Family Guard playback and mini-player fixes

Turning on Family Guard keeps clean audio playing, including during a
continuous stream or crossfade. If the current track is explicit, the
player skips it. If a blocked track has already reached the player or
mixer, Music Assistant clears it and resumes the clean track at its
current position.

The baby and **E** buttons stay above the mini-player artwork when their
state changes. This release pins server `117c3b345` and includes the `.15`
recording marks and `.14` Plexamp fix. Updating restarts Music Assistant
and interrupts playback.

## 2.11.1-alarmclock.15 — Family Guard and explicit track marking

In the mini player and fullscreen player, the crossed-out baby means Family
Guard is off. The green tick means it is on for that player. On the opposite
side, an outlined **E** means no explicit flag was found. A red **E** means
the track was flagged, even when Family Guard is off.

Tap the outlined **E** to mark the current recording for everyone on this
Music Assistant server. Family Guard skips it immediately during playback.
Tap a manual red **E** to undo the mark. Automatically detected flags,
including provider ratings and lyrics matches, are read-only. Manual marks
survive restarts and metadata refreshes. They follow the recording's source
IDs, so a separate clean release with the same title keeps its own rating.

This version pins server `b35006ee4` and includes the `.14` Plexamp fix.
Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.14 — Plexamp private library handoff

Plex Connect can now verify a handoff when Plex hides `/downloadQueue`
from anonymous or invalid requests. A `404` on either control proves
nothing about the caller. `/user` must reject both controls and accept
the caller. If it returns no identity, the configured server must also
return a unique match for the caller's queue ID, owner and speaker across
all configured music profiles on that server.

Missing or conflicting records block private playback. Music Assistant
still checks the exact library, user and player permissions. Private
controls also require a credential. These checks run at every log level.
This candidate pins server `66a45bb47`. Updating restarts Music Assistant
and interrupts playback.

## 2.11.1-alarmclock.13 — Diagnose Plexamp handoff failures

When a `/downloadQueue` control returns `404`, Plex Connect can now log
separate HTTP statuses for the anonymous request, invalid credential,
Plexamp caller and last configured profile checked. `None` means no status
was received. Even `comparison=matched` cannot authorise playback after a
control returned `404`.

These extra checks run only on sampled `playMedia` requests at INFO level,
with a shared four-second deadline. Plex may create empty download queues
without adding media or starting downloads. This candidate pins server
`0e40681f9`. Updating restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.12 — Plexamp account check API version

Plex Connect now requests Plex Media Server API `1.0.0` on every
`/downloadQueue` account check. The default legacy API predates that route.
If the server still returns `404`, private playback stays blocked. A live
Plexamp handoff is needed to confirm compatibility.

This candidate pins server `5dfd15edb`. Updating restarts Music Assistant
and interrupts playback. Account checks may create empty Plex download
queues without adding media or starting downloads.

## 2.11.1-alarmclock.11 — Plexamp handoffs with container metadata

Plex Connect now checks the account even when an authenticated `/user`
response contains counts, text or other metadata but no child elements or
recognised identity fields. That metadata never selects a user. The independent
queue comparison must find one matching profile, and Music Assistant still
checks player and library permissions. Partial or conflicting identities
cannot use this fallback.

This candidate pins server `adaad6c06`. Updating restarts Music Assistant
and interrupts playback. Verification may create empty Plex download queues
as described below. Live Plexamp playback still needs confirmation.

## 2.11.1-alarmclock.10 — Plexamp account matching

When Plex accepts a handoff but returns an empty `/user` container, Plex
Connect compares the caller's download-queue record with those of configured
profiles on the same server. The queue ID, owner and speaker must match one
profile. Private playback still requires Music Assistant permission for the
player and each library. Ambiguous or incomplete comparisons deny access.

This check may create an empty Plex download queue per account and speaker.
It adds no media and starts no downloads. Temporary diagnostics report the
comparison stage and status or match result without account or queue IDs.
Plexamp's temporary credentials still need verification on a real server.

This candidate pins server `156f4be67`. Updating restarts Music Assistant and
interrupts playback.

## 2.11.1-alarmclock.9 — Plex Connect identity diagnostics

The Plex server accepted the Plexamp handoff credential during testing of `.8`,
but the account fields could not be identified. This candidate recognises
explicit `userID`/`userUUID` and `userId`/`userUuid` pairs as well as `id`/`uuid`
on a user record. Private playback still requires an unambiguous verified
account, library and player match. Anonymous controls cannot take over a private queue.

The temporary `Plex identity check` log now includes a limited XML outline.
Only known element and identity field names appear; unknown elements are shown
as `other`. Values, credentials and media details are omitted. The real response
format and playback still need verification with Plexamp.

This candidate pins server `7c88bfdab`. Updating restarts Music Assistant and
interrupts playback.

## 2.11.1-alarmclock.8 — Plex Connect authentication candidate

Plex Connect asks the configured Plex server to verify the caller before using
private music. The Plex account must match a single Music Assistant owner with
access to the player and the requested library. Linking the speaker alone does
not grant access. If verification fails, private playback stays blocked.

For testing, `Plex identity check` log entries show the command, credential
presence, HTTP statuses, presence of identity fields and the owner match result.
They omit credentials, identifiers and media details. Repeated results are
limited to one per 30 seconds, up to 32 entries per player server instance.
An owner match alone does not confirm playback. Real Plexamp handoff and
follow-up commands still need verification on a linked speaker.

This candidate pins server `0aa15c108` and includes the Family Mode controls
from `.7`. Updating the app restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.7 — Family Mode

Tap the **shield** in the mini or fullscreen player. A highlighted shield with a
tick means Family Mode is on for that player’s queue. It starts off and is saved
per queue, so changing accounts doesn’t switch it off. Tap again to turn it off.

Family Mode skips tracks marked explicit, tracks with “explicit” in the title or
version, and tracks with recognised English swear words in available plain or
timed lyrics. This includes manual picks, albums, playlists, Autoplay and Infinite
Mix. Turning it on skips a flagged song already playing, or stops playback if
there’s nothing suitable left. Refreshing buffered audio may briefly interrupt
a song.

Unrated tracks without lyrics can still play. The filter uses metadata, so it
can miss explicit content or skip a clean track. It doesn’t screen live radio
or audio playing outside Music Assistant’s queue.

Updating the app restarts Music Assistant and interrupts playback.

The overlay pins server `87aaab8d3` and frontend `2.17.405.post1+alarmclock.profile1.diag1.ready1.filters2.family1`.

## 2.11.1-alarmclock.6 — seasonal calendars and dynamic frequency

In **Settings → Players → Playback → Autoplay**, select the account and tap
**Season first day** or **Season last day** to pick a month and day. Both
dates repeat each year, including seasons that run across New Year.

Turn on **Dynamic seasonal frequency** to gradually mix in more seasonal
tracks as the season progresses. The two sliders default to one in 12 at
the start and one in 3 at the end. Autoplay and Infinite Mix use the playback
owner's local dates and timezone. The setting starts off; switching it off
again restores the saved fixed interval.

See [source filter settings](https://github.com/DaFern/music-assistant-alarm-clock-server/blob/0b76291d1546a85d9a6b037371c6ef779b9734f3/docs/autoplay-source-filters.md).
Updating the app restarts Music Assistant and interrupts playback.

The overlay pins server `0b76291d1` and frontend `2.17.405.post1+alarmclock.profile1.diag1.ready1.filters2`.

## 2.11.1-alarmclock.5 — per-account Autoplay filters

In **Settings → Players → Playback → Autoplay**, **Editing user** opens on your
account. Choose whose settings to edit, then save or undo filter edits before
switching accounts. Each user has their own enable switch, exclusions, seasonal
sources, dates, timezone and spacing. Previously selected accounts inherit the
old rules until first edited. Other accounts start with filters off.
Autoplay and Infinite Mix use the playback owner's settings.
See [source filter settings](https://github.com/DaFern/music-assistant-alarm-clock-server/blob/7248691cc8dc0d84c880541b3ac5aca6933cda75/docs/autoplay-source-filters.md).
Updating the app restarts Music Assistant and interrupts playback.

The overlay pins server `7248691cc` and frontend `2.17.405.post1+alarmclock.profile1.diag1.ready1.filters1`.

## 2.11.1-alarmclock.4

In **Settings → Players → Playback → Autoplay**, choose users, excluded music
sources and seasonal music sources from multi-select lists. Existing selections
are recognised, and unmatched entries remain visible until removed. Editing a
source list stores instance IDs in the existing text format.
See [source filter settings](https://github.com/DaFern/music-assistant-alarm-clock-server/blob/317ba709abe889c63a506203d628792bac556787/docs/autoplay-source-filters.md).
Updating the app restarts Music Assistant and interrupts playback.

The release Dockerfile uses the official multi-architecture server image.
`release211/server.patch` combines the fork at `317ba709a` and the app changes
against upstream `a94178f4a`. The build checks the upstream wheel, verifies
all 47 file entries before installation and checks the installed bytes.
`tests/integration/server-211-tests.patch` applies to the fork checkout for
offline tests only.

## 2.11.1-alarmclock.3

Infinite Mix (Library) and Infinite Mix (Favorites) use the playback owner's
existing Autoplay source exclusions and seasonal interval, even with Autoplay
off. Explicitly selected music remains subject to normal access permissions.
See [source filter settings](https://github.com/DaFern/music-assistant-alarm-clock-server/blob/ba8246b051b024af11e5e3964a4a63dacc290adb/docs/autoplay-source-filters.md).
Updating the app restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.2

Reports confirmed pre-playback alarm failures by category and releases the
failed track. HA-Alarm-Clock `a0dc67f` can then retry once after five seconds
and use a repeating chime on an idle speaker. Unconfirmed starts stay blocked.
Updating the app restarts Music Assistant and interrupts playback.

## 2.11.1-alarmclock.1

Updates the server to 2.11.1 and the frontend to 2.17.405.post1. Keeps the
alarm companion, guarded snooze, Alexa recovery, chapter navigation, playback
profiles and Plex Connect changes. A rate-limited playback start now retains
the newly loaded queue for retry.

## 2.10.14-alarmclock.19

Adds `guarded_snooze` for HA Alarm Clock [issue #8](https://github.com/DaFern/HA-Alarm-Clock/issues/8).
Pair with HA Alarm Clock `8b1bfa0`. After an uncertain stop the companion can
reconcile the original alarm session and recognise a confirmed manual pause.
Recovered wake-ups check the queue again under its playback lock and consume
the release once. A takeover or missing release prevents the recovered start.
Updating this app restarts Music Assistant, interrupting playback.

## 2.10.14-alarmclock.18

Prevents native Alexa playback requests from running without their playback
mutex while an older operation is still retrying or cleaning up. Previously,
the 30-second unlocked fallback could let a delayed old Stop interrupt a newly
accepted playlist.

Native Alexa playback now waits up to **120 seconds total**, proceeding as soon
as ownership is available. If still busy, the request fails with an actionable
error without entering the command body. Other providers and non-playback
purposes retain their existing 30-second fallback. Re-entrancy, waiter
cancellation, volume independence and group cleanup remain intact.

No older announcement is cancelled/preempted, no automatic Resume is added,
and Amazon retry behavior is unchanged. This is an ordering/safety fix, not a
guarantee of playback during an Amazon outage. The bedtime scripts are unchanged.

Only one runtime method and a timeout constant change, in one packaged module.
The separately hash-guarded installer follows the frozen `.17` layers; native
checks require the exact final source and build proof. All earlier Plex, Echo,
profile/permission, queue, chapter, history, Autoplay, catalogue, alarm and
frontend fixes remain intact. No dependency, credential or Core changes.

Local preparation passed 26 focused tests and the recorded broader selections
(1,366 executions, five expected skips, no failures; selections overlap).
Release installer/provenance tests and exact-commit native amd64/arm64 CI gate
publication. Mocked-I/O race tests and startup checks are not physical bedtime
handoff acceptance.

Create a fresh app-only backup immediately before updating. The update restarts
Music Assistant once and briefly interrupts listening/alarms, not Home Assistant.

# Music Assistant — 2.10.14-alarmclock.17

Preserves actionable Plex reauthorization failures instead of converting them to
missing tracks, and withdraws unconfirmed direct Echo flow state after delivery
has disappeared and its buffered-audio grace has elapsed.

The new poll-side check requires the same native player, queue/session, URL,
media object, command generation and producer log. Active delivery, accepted
matching Echo observations, announcements, groups, foreign sources and in-flight
actions protect playback. Unknown live durations are not guessed. This is a
withdrawal of MA's optimistic state, not a claim that physical/native Echo audio
has stopped; no device commands or background retries are added.

A runtime-only fault marker preserves queue items/order, ownership/profile,
parked/resume positions and history. Inferred Idle does not credit or finish a
track, mark the queue ended, refill it or automatically resume it. An explicit
new play resets the marker. Existing eligible-provider selection, permissions,
rate-limit priority and genuine missing-item behavior remain intact.

The six-module, hash-guarded overlay follows all `.16` layers in Docker.
Cumulative native verifiers require every reviewed before/after link and final
hash, not a permissive hash allowlist. Native recipe fixtures reconstruct only
checksum-verified `.16` input bytes from the installed image, without a host
cache. The immutable base, dependencies, frontend recipe and existing CI
workflow remain unchanged; new tests use its existing integration discovery.

Local preparation passed 37 focused tests plus existing regressions (1,293
selection executions, six expected skips; counts include repeated announcement
selection). Additional release/provenance guards and native amd64/arm64 builds
gate publication. No physical-device acceptance is implied by tests or startup.

**Expired Plex credentials still require normal UI reauthorization.** This
release neither changes credentials nor repairs queue entries already marked
unavailable. No bedtime-script, queue, permission, Kiosk or HA Core changes.
Back up the existing Music Assistant app immediately before update; the update
restarts only that app once and briefly interrupts listening/alarms.

# Music Assistant — 2.10.14-alarmclock.16

Fixes a fallback Alexa announcement leaving Music Assistant optimistically
Playing after the clip's lifecycle ends. That stale state could expose an old
queue item/time anchor as if it were still playing, producing an hours-long
counter for a few-minute track.

The announcement controller notifies the player only after playback restoration
and after announcement suppression is cleared. The new base callback is a no-op.
Alexa withdraws temporary state only if its raw media is still that exact clip
object; resumed/new content, even a different clip with the same URL, is untouched.
Cleanup invalidates pending observations but sends no Stop/Resume/API command.
Existing freshness, stream/session identity, recovery and announcement guards
remain unchanged. This withdraws MA's transient state; it does not claim native
audio on the physical Echo has stopped or attempt to stop Amazon Music.

The reviewed three-module patch is applied by a build-time pure-Python installer
after all `.15` overlays. Every input, preserved module, unique edit, output and
syntax check completes before replacement. The installer records its manifest
and source hashes; native CI verifies all three installed modules alongside the
unchanged profile modules and frontend. No Git or dependency resolution is needed
for this new runtime-image step.

Preparation reproduced 111,648 seconds for a 199-second track on unchanged code,
versus Idle with its 48-second parked position on the candidate. The preparation
selection passed 967 tests with six expected historical/native-only skips.
Additional build-installer guards now run through the existing native integration
test step. Exact-commit native amd64/arm64 validation still gates publication.

The immutable base, frontend, account/queue ownership, items, bookmarks, provider
eligibility and every prior Alexa, chapter, catalogue, Plex, Autoplay and alarm
layer remain intact. No bedtime script, Kiosk APK or stable/security upgrade.
Take a fresh app-only backup before updating the existing app. Updating restarts
Music Assistant once and briefly interrupts listening/alarms, not HA Core.
Live state inspection does not replace physical acceptance of a later announcement.

# Music Assistant — 2.10.14-alarmclock.15

Fixes the playback-library label remaining at `Unknown — not_ready` even after
the application has authenticated and initialized. The label previously checked
the obsolete `store.apiInitialized` flag, which the application never sets.
It now uses the real `api.state === ConnectionState.INITIALIZED` lifecycle for
the authorized read, event/poll subscriptions and reconnect/session invalidation.
The independent transport guard and stale-response/privacy protections remain.

The regression failed on unchanged `.14` with zero profile requests despite an
initialized real API/store. The repaired frontend passed all 3,243 local tests,
including 14 added lifecycle cases. The chapter-display test's incomplete API
mock now declares its uninitialized state; its assertions and production chapter
code are unchanged. Type checks, focused lint/formatting, recipe guards and a local
production JavaScript bundle also passed. Native release-image validation on
both architectures is still required before publication/deployment.

The frozen `.13` and `.14` patches/build recipe remain unchanged. A separate
guarded third layer and builder produce
`2.17.297.post4+alarmclock.profile1.diag1.ready1`; build/install proofs verify
all three patch hashes, wheel/version and every installed asset. Server modules,
permissions, playback attribution, data, queues, provider eligibility and all
earlier Plex, Alexa, chapter, catalogue, Autoplay and alarm fixes stay unchanged.
No Kiosk APK change or upstream/security upgrade is included.

Create a fresh app-only backup before updating the existing app. The update
restarts Music Assistant only and briefly interrupts listening/alarms, not
Home Assistant Core. Deployment/asset verification does not itself prove the
affected authenticated session's next profile response or physical acceptance.

# Music Assistant — 2.10.14-alarmclock.14

Adds diagnostic outcomes to the playback-library label without changing its
visible text, queue attribution or existing name-visibility permissions. The
label title/DOM marker distinguishes a successful `server_unknown` response from
`lookup_failed`, `invalid_response`, and pending/disconnected/empty/external states.
New `[playback-library]` browser debug messages contain only fixed outcome codes,
never account/queue identifiers, names, response bodies or arbitrary error details.
Repeated outcomes are deduplicated and obsolete responses/errors are discarded.
The API client's pre-existing separate error logging is unchanged.

This is **diagnostics, not a confirmed fix** for the reported Kitchen Screen
`Library: Unknown`. A valid `Megan` display name already qualifies; no username
fallback, account edit, permission change, provider change or queue reassignment
is included. The same authorized read is shared by both player views.

The reviewed diagnostic patch is applied as a guarded second layer on the exact
`.13` frontend source. Its wheel is separately identified as
`2.17.297.post4+alarmclock.profile1.diag1`; installed asset hashes, both patch hashes
and the wheel/version are verified. The immutable runtime base, all server modules
and every prior Plex, catalogue, Alexa, chapter, seasonal Autoplay and alarm layer
stay unchanged. No dependency upgrade or issue #2 work is included.

The existing native amd64/arm64 workflow must pass before publication. Before
updating, create a fresh app-only backup; the update restarts Music Assistant only
and briefly interrupts playback. No Home Assistant Core restart is required.
Local preparation passed focused diagnostics/runtime guards, type checks, lint
and the static frontend build. Its full frontend run passed 3,228 of 3,229 tests:
one AI-radio prefetch timeout reproduced on unchanged `.13`; no assertion or
timeout was weakened. Exact release-image CI is the deployment gate.

# Music Assistant — 2.10.14-alarmclock.13

Preserves the active playback library on Add/Play next and adds a permission-safe
`Library:` label to both the compact player and expanded Now Playing. Ordinary
viewers cannot read private account names; the label uses truthful Private,
Shared, External, Unknown and empty-queue fallbacks. Generic queue events do not
broadcast account IDs or names.

The server overlay comes from `9564c3cdebbf2c95b87239d500edb0f9fc06060a`.
Provider eligibility is intersected with the requester and playback profile;
restricted/failed resolutions cannot replace profile attribution. Dynamic pool
preparation is staged, and container history is deferred until successful enqueue.
In-memory rollback does not undo an audio command already sent to a physical
device; uncertain dispatches are not blindly retried.

The frontend stays on `2.17.297.post4` with the reviewed local patch. A disposable,
immutable Node builder verifies every pinned source-file checksum and the frozen
lockfile, then builds a local-version wheel. No Node/build tooling is added to
the running app. Installation checks the original frontend, verifies wheel/asset
hashes, resolves no dependencies and proves other runtime distributions unchanged.
The immutable MA base and every cumulative `.12` Plex, catalogue, Alexa, chapter,
seasonal Autoplay and alarm overlay are retained.

The existing native amd64/arm64 workflow runs all frontend tests during its image
build and verifies the final server modules, every installed frontend asset,
profile permission/queue behavior, and the existing regression suites. No separate
candidate workflow, stable/security upgrade #2, speaker routing or permission
setting change is included. The pre-existing transfer ownership gap stays separate.

Before activation, require both native architectures to pass and create a fresh
backup of the existing app. Updating restarts **Music Assistant only**, interrupts
listening/alarms and preserves the app slug, options and data. No HA Core restart
is needed. Keep `.12` and its backup for rollback. Unit tests/builds and isolated
label layout fixtures do not establish physical Android/speaker acceptance.

# Music Assistant — 2.10.14-alarmclock.12

Fixes overlapping Plex Connect startup/teardown that could produce occupied-port
errors and repeated aiohttp listener-cleanup failures. Provider loads are now
serialized per instance, not globally. Plex Connect coordinates listener setup,
keeps saved ports when available, cleans up failed/cancelled startup, makes
repeated shutdown safe and cancels stale registration before listener teardown.

The exact reviewed server changes to `mass.py` and the two Plex Connect modules
are applied as a final build step with complete input/output hashes and syntax
checks before any writes. No credentials, player identities, account selection,
queue behaviour, discovery protocol or database schema changes. The immutable
base and every `.11` catalogue/Alexa/chapter/seasonal/alarm overlay are retained.
Regression cases copied exactly from the server commit run through the existing
native amd64/arm64 integration-test step; workflow policy remains unchanged.

Server source: `be4c14135db6655c264aa10819d3cf01479e34f4`. The broader server
selection passed 1,682 tests; the final lifecycle suite passed 20 network-blocked
cases. Full pre-commit added no diagnostics beyond the unchanged baseline
(137 typing errors and 44 method-order warnings). Reconstructed `.12` passed
25 lifecycle/installer, 24 catalogue, 93 chapter, 26 Alexa, six replay and seven
other integration checks, plus 451 alarm checks with five historical skips.
Both new suites also passed through the existing integration discovery step.
All test I/O was mocked/network-blocked; strict alarm-template parity passed.
The reconstructed source differed from `.11` in exactly the three patched modules.

Native CI must pass before activation. Back up the existing app first; installing
restarts **Music Assistant only** and interrupts listening/alarms, not HA Core.
Build/source tests do not establish physical Plexamp acceptance. No forced sync,
playback, re-linking or settings change is included.

# Music Assistant — 2.10.14-alarmclock.11

Backports account-scoped catalogue reconciliation from server commit
`815c3b04d10b86afa3d3cb9eba3e87c2d806df9d`. After a complete successful sync,
Plex albums/tracks/audiobooks and Audiobookshelf audiobooks remove mappings for
items the connected account can no longer access, even without a previous-sync
cache. Other account mappings are not targeted. Disabled sync deletions, known
skipped items and incomplete runs retain their existing safeguards.

Audiobookshelf Browse includes only expanded, playable books from the account's
listed page; missing details are reported as skipped, not treated as revocation.
No credentials, provider settings, source assignments or database schema change.
Existing scheduled/startup syncs use the fix; the update does not explicitly
request a sync. Normal sync can change the library's account-specific mappings.

The final build step checks all three complete input/output hashes and syntax
before writing. Its output is byte-for-byte the reviewed server source. The
immutable base image, dependencies and every existing `.10` Alexa, chapter,
seasonal Autoplay and alarm overlay remain unchanged. Native amd64/arm64 CI must
pass before activation; offline tests do not establish live account acceptance.

Local source reconstruction passed 24 new catalogue/installer checks, 93 chapter
checks, 26 Alexa checks, six replay checks, seven other integration checks and
451 alarm checks (five additional historical alarm cases skipped). The catalogue
suite also passed through the existing integration-test loader. Two old-code
negative controls reproduced the revoked-mapping/Browse failures. All these
tests blocked network access; strict alarm-template parity also passed. These
results are source-level checks, not a local container build.

Take a fresh app backup before installing. Updating restarts **Music Assistant
only** and interrupts listening/alarms; no Home Assistant Core restart is needed.
Keep `.10` and its backup for rollback: reinstalling old code alone does not
undo mappings already changed by a successful sync.

# Music Assistant — 2.10.14-alarmclock.10

Adds `sleep_aware_replay` for the matching HA Alarm Clock integration. A
confirmed speaker Stop/Pause while the linked sleep helper remains on can
replay the exact alarm item once per command sequence, without another briefing
or resetting the separate stalled-recovery budget. The companion retains
session/item/source/group checks, manual volume and the original music
restoration snapshot. Failed or uncertain replay dispatches are not blindly
repeated.

This is a final, hash-guarded build step after all existing `.9` overlays.
The chapter, verified-stop, Autoplay filters, lost-flow and Plex/Alexa recovery
code remains; the immutable base, app slug, options and data layout are unchanged.
Native CI checks strict alarm-template parity against
`HA-Alarm-Clock@a04adddc205ebb2b88a4bc759ab7406d8fabc3a6`, whole final-controller
hashes, all unchanged chapter/alarm method hashes and both native architectures.

Updating restarts Music Assistant and interrupts listening. Back up first.
The matching HA files must be installed separately, preserving live voice-snooze
changes, and loaded by the user's manual Core restart. Build/test success does
not establish physical Echo/phone acceptance or resolve earlier audio faults.

# Music Assistant — 2.10.14-alarmclock.6

Restores missing chapter metadata when a sparse audiobook object is queued
from the MA UI. This updates the existing app only; publication/build results
do not by themselves establish activation or live UI acceptance.

The Office browser snapshot showed a playing audiobook queue whose current
item and listed item both lacked `metadata.chapters`. A fresh full-library
lookup still returned all 20 entries. The installed frontend already supports
clickable chapters in Now Playing; it needs those chapters on the queue item.

The existing resolver accepts sparse UI audiobook objects without retrieving
their full chapter metadata. This adds one metadata-only lookup before
the existing audiobook resume calculation. It copies chapters only from the
exact same audiobook URI into detached item/metadata copies, without adopting
the fetched item's bookmark, account, provider identity or other metadata.
Already populated books and normal music paths are unchanged. Missing provider
metadata leaves ordinary book playback working; explicit unavailable chapter
selection still fails instead of playing a different part or another book.
Provider exception text is not logged, and request cancellation propagates.

The build-time installer checks the original resolver's complete source hash,
requires both edit anchors exactly once, and verifies the resulting resolver
and new helper hashes before writing any candidate. The four existing `.5`
chapter modules remain byte-for-byte unchanged. No frontend, dependency, base
image, app slug, options, Alexa skill, bedtime script or data migration changes.

Local checks on Python 3.14.10 / music-assistant-models 1.1.205:

- Unmodified `.5` resolver: the sparse-UI queue-metadata regression failed as
  expected; the patched resolver passed.
- Chapter/metadata/installer/race/preservation: 93 tests passed, including 16 new
  audiobook metadata cases and four additional installer-guard cases.
- Alexa: 26 passed; integration/Plex/recovery: seven passed.
- Alarm: 400 run, five skipped, no failures. Total: 526 run, five skipped.
- Strict alarm template parity, all six installed-source hashes, focused Ruff
  checks and `git diff --check` passed.

These were isolated cached-source tests with mocked I/O, not a built image or
live HA playback test. In particular, local aiohttp is 3.14.3 rather than the
previous CI image's 3.14.4. Fresh native amd64/arm64 build/proof checks remain
required before activation. The fix hydrates newly enqueued books, not already
persisted chapterless queue items. Updating restarts MA and interrupts audio;
back up the existing app first. Requeueing or playback tests require approval.
This does not establish the cause or repair of the separate Alexa command
failure, spoken recognition, seek audibility or bedtime handoff.

# Music Assistant — 2.10.14-alarmclock.5

Adds explicit voice chapter navigation for the matching Music Assistant Alexa
skill: numbered, next and previous chapter within the actively playing audiobook.
Normal music skip and existing alarm, Alexa recovery and Plex behaviour remain.
This is an update to the **existing** `music_assistant_alarm_clock` add-on:
same slug, options, private data paths and immutable base image; no new MA app.

The build-time installer first checks the complete .4 controller and helper
SHA-256s, validates all four reviewed chapter source files and compiles them,
then installs them into the new image. A changed input fails the build rather
than patching unknown code. There are no dependency changes or startup downloads.

The chapter overlay was rebased onto the actual pinned .4 wrapper output:
controller `121b8a5dccbf5e80ff6736e831a04451856ead77f9b5e56d9484b329de9fc797`,
reconstructed from server `6beb203123a01337161d13262cccff91ba28fd38`,
the unchanged Alexa installer and alarm templates at
`9afed6a789f806eeb36e5a290145f85f77156993`. Both native CI builds
independently reported that same .4 controller hash. The original cached review
controller was older; it is not accepted by the installer.

In particular, .4's stalled-playback recovery, fresh player-report watchdog,
external command/volume protections and existing Alexa recovery remain intact.
Regression tests compare the preserved methods to the actual .4 source and
exercise fresh-report, gap, position-advance and new-session watchdog behaviour.

The new commands require queue-control scope, an authenticated principal and
the existing player permissions. The server selects the chapter and binds a
short-lived ticket to the current queue, item, audiobook, account and playback
session. Under the normal playback lock, it compares again immediately before
position mutation. Stale sessions and changed books cannot receive an old seek;
duplicates cannot seek twice and uncertain outcomes are not blindly retried.
The chapter path never skips to another book on a provider error.

Matching Alexa handlers/model are required to expose chapter commands. Until
those are deployed the new API is passive. Invocation remains **music assistant**;
`custom actions`, bedtime questions, HA scripts, volumes and fade timing are
unchanged. Existing progress is never copied or directly rewritten.

Native amd64/arm64 image build, actual-runtime chapter race/installer tests and
existing alarm/Alexa/Plex regressions must pass before activation. Back up first
and update only when no alarm or listening is active: updating restarts MA.
No HA Core restart is required. Keep the .4 image/build and backup for rollback.
Offline tests/builds do not establish audible speech recognition, real seek
propagation, chapter-end stopping or the bedtime music handoff.

# Music Assistant — 2.10.14-alarmclock.4

Pins the corrected companion to
`DaFern/HA-Alarm-Clock@9afed6a789f806eeb36e5a290145f85f77156993`.
The stall watchdog now requires advancing player position-report timestamps;
locally refreshed queue timestamps cannot spend the recovery attempt. Missing
or stale player reports do not authorize recovery or establish audible playback.
The matching HA code displays Playback failed on the card and phone after an
error/block, keeping the existing run controls and avoiding another screen wake.

The immutable base, Alexa/Plex overlays, app slug, options and data are unchanged.
Native amd64/arm64 build, runtime regression and template-parity checks must pass
before installation. Updating restarts Music Assistant; matching HA code needs
its approved Core restart. Back up first and avoid an active alarm. These
corrections do not explain the 1 December speaker silence or prove audibility.

# Music Assistant — 2.10.14-alarmclock.3

Pins the alarm companion templates to
`DaFern/HA-Alarm-Clock@9e03a2d3168d242e58c50765d72a791dfa451968`.
Adds `stalled_playback_recovery`: after 30 seconds of fresh zero-second
position reports, the matching HA integration can request one ownership-checked,
music-only recovery per ring. Recovery never repeats speech or replaces the
queue; uncertain attempts and another stall fail visibly rather than looping.
The matching integration and saved-alarm Tests retain Snooze/Dismiss, takeover,
restoration and manual-volume protections.

The exact 2.10.14 base digest, Alexa recovery/timeline hooks, Plex changes,
installer hash guards, app slug, options and data are unchanged. Both native
architectures must pass the existing wrapper build/import/regression/AST checks
before live installation. Updating restarts Music Assistant and interrupts
playback; back up first and avoid an active alarm. The matching HA integration
also requires its separately approved Core restart. Physical audible recovery
is not established by build or offline tests.

# Music Assistant — 2.10.14-alarmclock.2

Replaces `internal_error` after a rejected unauthenticated local Plex connection
with a clear explanation that Plex authentication is required, directing users
to **Plex account (recommended)**. This applies to adding and reconfiguring a
source; it does not change credentials or weaken Home profile authorization.

Server source: `6beb203123a01337161d13262cccff91ba28fd38`. Only Plex setup and
message files changed from .1. Alarm/Alexa installers, their input guards, the
timeline helper and pinned alarm templates are retained unchanged.

Immutable base:
`sha256:2f4d49da3c8ec94093ce822fd7b6789367f26ae56e4432175d4e892a73200356`.
See [release validation](../docs/2.10.14-alarmclock.2.md) for build evidence and
test limitations.

The app slug, options and data paths are unchanged. Installing this update
restarts Music Assistant only; no Home Assistant Core restart is required.

# Music Assistant — 2.10.14-alarmclock.1

Updates the server base to stable 2.10.14 while retaining the alarm, Alexa
recovery, Plex Home and per-player Plex queue repairs. Server source
`4a57a28ee9b3b99ac9bd8e489f93440e640f0d70` is published on
`DaFern/music-assistant-alarm-clock-server:ha-alarmclock-2.10.14`; the previous
2.10.12 source line remains available for rollback.

The immutable base index is
`sha256:19ebf5aac6c42b7a3f41b3e316f033b5a0f03d88e7943f9e393712efef625969`.
Native amd64 and arm64 candidate startup and final wrapper checks passed.
The existing Alexa method and timeline helper are unchanged; installer input
hashes were regenerated against the reviewed merged source without disabling
guards. Alarm templates remain pinned by commit and checksum.

See [the integration report](../docs/2.10.14-integration.md) for CI evidence,
test skips, baseline check failures and physical-acceptance limitations.
The queue identity repair still needs live multi-player/Plexamp acceptance.

Updating restarts **Music Assistant only**, interrupts audio briefly, and
preserves the existing app slug, options and data. Take a fresh app backup and
avoid an active alarm. No Home Assistant Core restart is required.

# Music Assistant — 2.10.12-alarmclock.10

Adds Plex Home profile selection, transient PIN entry and encrypted profile-scoped
source credentials for [issue #6](https://github.com/DaFern/HA-Alarm-Clock/issues/6).
Existing sources are not automatically changed. Reconfigure or add a Plex source
to select a Home profile; use the existing MA user source filters to assign it.
Failed profile authorization never falls back to the owner's Plex identity.

The server deployment merge is
`DaFern/music-assistant-alarm-clock-server@afbf2fa71225f7100727233d17b5d0cd14750c7c`.
It preserves the alarm-bearing source from the previous image. All .9 Alexa
recovery, timeline and queue-mode/external-dismissal installers remain unchanged.
The app slug, options and data directory stay the same.

The immutable base index is
`sha256:6e2892d6283fc146408223402f3210cdd4d8c12810c5ffa8e13c8cf7107d6db5`.
[Candidate CI 46160494472](https://github.com/DaFern/music-assistant-alarm-clock-app/actions/runs/46160494472)
passed isolated native amd64 and arm64 HTTP boot, installed source hashes and
Plex Home identity probes. Anonymous index access and both architectures were
verified separately. Local checks passed 365 focused server tests and 26 Alexa
recovery tests; full-project type checking retains its documented baseline errors.
The final wrapper build/regressions must pass before live deployment.

Updating restarts MA and interrupts audio. Back up the current app first and
avoid an active alarm. This is not a Home Assistant Core update. Real Plex Home
acceptance with household profiles, permissions, playlists, PINs and reauthorization
remains required; build/startup tests do not prove those live account behaviors.

# Music Assistant — 2.10.12-alarmclock.8

The app and sidebar now use the Music Assistant name and icon. Alarm setup,
editing and playback messages refer to Music Assistant instead of a development
server. The existing app slug, data, queue handling and Alexa recovery patches
are unchanged.

# Repeat/Autoplay compatibility — 2.10.12-alarmclock.7

Scheduled alarm playback temporarily suspends enabled Repeat/Autoplay settings,
then conditionally restores the saved values on Snooze/Stop or guarded cleanup.
Matching HA integration source: `DaFern/HA-Alarm-Clock@8606f2d`.
The installed server advertises `queue_mode_lease`. The legacy experimental test
still requires those modes off. Grouping and ambient overlays remain unsupported.

This build retains the exact base image, Alexa recovery API and timeline patches
from .6. The new controller templates are pinned by commit and SHA256, downloaded
only during image build, and applied only after verifying the complete .6
controller hash. No data migration or provider-setting change is included.

Before updating, back up the existing app. Updating restarts Music Assistant and
interrupts playback; choose a time without an active alarm. After updating,
the matching HA integration still needs deployment and a separately approved Core
restart. Verify actual bedroom playback and mode restoration; CI is not physical
acceptance. Retain the .6 backup/build for rollback.

# Alexa timeline recovery — 2.10.12-alarmclock.6

Promoted from tested candidate commit `52da456d2182b047ea109db4c5f5d53dbc4fb6ef`.
Native amd64 image build, installed API/helper import, stream-hook verification and
26 focused runtime tests passed in CI run 44828182905. Physical acceptance of this
version remains pending; promotion does not install or restart a live app.

The pinned stream producer replaces `flow_mode_stream_log` whenever the same
session's URL is opened again. A late Alexa failure can therefore carry an
elapsed offset from the original connection, while the recovery API sees a short
new log. This candidate snapshots timing metadata immediately before that log is
replaced, for Alexa players only. It preserves seek positions, speeds, durations
and actual per-item streamed seconds; no audio or provider URLs are retained.

Snapshots expire after 120 seconds from replacement, with at most eight per queue,
32 queues and 256 entries per snapshot. Overflow refuses recovery. Only histories
from the current queue/session participate. Multiple valid timelines must agree
on item and position; otherwise recovery refuses with `ambiguous_stream_timeline`.
Incomplete boundaries still fail closed. The existing permission, session,
player, output/group, pause, takeover and retry-limit checks remain in force.

Both the controller and stream producer must match their pinned source hashes
before build-time changes are written. A small helper is installed beside the
controller. There are no data migrations, audio buffer changes, provider limit
changes or transport polling loops. The skill protocol is unchanged.

26 local offline recovery tests pass, including a reproduction using the reported
Dining Room offset (194517 ms), immutable seek/duration metadata, ambiguous history,
TTL expiry, new sessions, bounds and pause safety. Helper/controller compilation and diff checks pass. The full pinned flow module uses Python 3.14 syntax and cannot compile under the local Python 3.12 interpreter; its compilation is checked during the image build.
The repo's `pre-commit` executable is unavailable locally. Native image build/import
and runtime unit tests are defined in the existing candidate CI workflow. These
checks do not prove a fix for Office's missing failure callback or the cause of
simultaneous reconnects. Physical acceptance remains pending.

---

# 2.10.12-alarmclock.5 — Preserve stream identity across codec conversion

The Alexa skill rewrites MA flow URLs to MP3. Match the flow mode, session, queue, initial item and output-player filename while allowing known output-codec suffixes to differ. Retain all stale-session, permission, current-source, queue-state and retry guards. Focused tests cover format conversion and mismatched session/item/queue/output-player identities. No NAS module change or data migration is needed. Physical recovery acceptance remains pending.

# 2.10.12-alarmclock.4 — Alexa player-state compatibility

Fix the controlled-test AttributeError by checking group/sync membership on `player.state`, matching the pinned server's PlayerState model. Regression fixtures deliberately omit direct `active_group` and `synced_to` attributes and cover both grouped and synced rejection. No database, configuration or NAS module change is required. Physical recovery acceptance is still pending.

# Alexa offset recovery candidate — 2.10.12-alarmclock.3

This update preserves the existing app slug, base image and data schema. It adds the authenticated `player_queues/recover_alexa_flow` command, requiring queue-control scope and the existing player-permission check. It is used only by the matching NAS Alexa skill offset-recovery module.

Recovery requires a correlated Alexa playback failure and stopped event for the same stream token. The server uses its flow timeline and Alexa's stopped offset, never its advancing wall clock, and requests a fresh stream at the mapped queue item with a two-second rewind. It preserves queue items, rejects stale sessions, changed sources, grouped/paused/finished queues, ambiguous timing and missing media, and allows at most two attempts per queue per 120 seconds. An uncertain dispatch is consumed, not retried.

The Docker build verifies the exact original controller SHA256 before inserting the API and compiles the result. No startup downloads, dependency changes, database migrations, provider-setting changes or automatic playback tests are included. The CI build/import checks and offline tests do not prove audible recovery; a controlled physical test remains required. This is recovery after supported failures, not proof that the underlying handoff fault is fixed. Failures with no Alexa event are not recovered. Protection against every cross-device race in the existing shared-stream transport is outside this patch.

Before updating, back up this existing app through Supervisor. Do not migrate to a new slug or copy databases. Keep the .2 app build/backup for rollback. Deploy the server first and verify the new command is registered, then install the matching NAS skill module. Leaving the NAS module absent makes the new command passive. Keep fixed 48 kHz enabled during acceptance.

---

# MA – HA Alarm Clock

Dedicated app slug: `music_assistant_alarm_clock`. Version:
`2.10.12-alarmclock.2`. Experimental until live Supervisor/physical acceptance.

The Dockerfile pins the multi-architecture GHCR index:

```text
ghcr.io/dafern/music-assistant-alarm-clock-server@sha256:8a6fa5278b043c6f3f3afbe12728a7261657f900ec8c669d05318017f8a02bba
```

Companion source: `f0c825c708fcca577430aac46aa30f8cbf23b79b`, containing
the `aabb3e2` alarm lifecycle plus upstream Plex Connect backport `8258287`.
Matching HA integration source: 0.7.0b6 at `1bfd8db`; this does not deploy it.

[CI run 44572767798](https://github.com/DaFern/music-assistant-alarm-clock-app/actions/runs/44572767798)
passed on independent native amd64 and arm64 runners: fresh-data HTTP readiness,
Plex Connect import and hashes of all 12 overlaid source files. Registry manifest
bytes matched the index digest and anonymous pulls were available. CI did not
test Supervisor ingress, live providers, discovery or physical speakers.

The promoted manifest passed the app-linter JSON schema at
`frenck/action-addon-linter@d51677290aef26cdfc835271dd3c7343ce502809`, plus
checks for unique slug, option/schema alignment and types, architectures,
manual boot and exact Dockerfile digest. The registry index hash/platforms were
rechecked anonymously during promotion. Live Supervisor installation validation
is still pending; schema checks do not install the app.

## Installation and startup are separate approval gates

Add this repository only with live action-time approval:
`https://github.com/DaFern/music-assistant-alarm-clock-app`.
Select **MA – HA Alarm Clock**, not the unchanged upstream app definitions also
present in this fork. The repository-prefixed Supervisor slug must be discovered
from the store after adding it; do not guess it.

The app omits `image`: Supervisor builds a tiny local wrapper from the immutable
`FROM` index, inheriting the tested image's entrypoint and private `/data`.
Manual boot is the default. Leave watchdog and automatic updates disabled during
acceptance, and do not click Start or enable the sidebar until separately approved.
Installation/build without starting the container should not stop DEV; it still
uses host disk/network/CPU, so confirm at action time and monitor the build.

**Do not start alongside DEV unchanged.** The app uses host networking, ingress
port 8094 and the upstream MA server/stream/provider ports. Port mappings cannot
isolate a host-network app. A concurrent start is not a safe non-disruptive test.
A boot-only test needs an explicitly approved DEV maintenance window, or a
separately designed and validated isolated-network/different-host test.

## Rollback prerequisites and read-only preflight, 2026-11-19

- Supervisor 2026.11.0: healthy/supported, amd64; HAOS 18.3; 284.1 GB free.
  No active Supervisor jobs or Resolution issues were reported.
- DEV `d5369777_music_assistant_dev`: started, installed app version
  `2.11.0.dev2026111703`. Stable `d5369777_music_assistant`: already stopped,
  installed version `2.10.12`. Preserve those observed states.
- The dedicated fork was not registered in the live store; no custom app was
  installed. No store refresh, install, app start/stop, provider change or HA
  integration change was performed for this preflight.
- Backup `ffa20773` (2026-11-19 11:23 UTC) includes HA, its database and DEV.
  Full protected backup `8d8a878b` (00:00 UTC) includes both MA apps and HA,
  but reports HA history database excluded. Both report no failed components.
  Inventory is not a restore test; confirm access to the protected backup's
  encryption key and retrieve an off-host copy before a maintenance window.
- These backups predate later activity. Before any stop/start or migration,
  obtain approval for fresh matching DEV/stable/HA backups; prefer the supported
  app backup flow and avoid copying a running database. Do not restore the older
  HA+DEV backup over current settings just to test installation.
- Preserve current DEV/stable app images, private data, source pins and frontend/
  provider repository choices. The safe app inspection API withholds repository
  strings; their exact live values were **not independently verified**. Capture
  them securely through the app UI at action time, without publishing credentials.
  Historical DEV source `46b4183` is not a fresh runtime-pin verification.
- Preserve the current HA MA integration connection, alarm settings and deployed
  integration files; HA 0.7.0b6 remains a source candidate, not deployed here.
- Existing DEV logs include Plex PlayQueue 404s, Plex timeouts and Alexa
  throttling. This app's CI boot result does not prove those live issues fixed.

For a later boot-only test: confirm no alarm/playback is active, record DEV's
running state, install without starting, then request separate stop-DEV/start-
custom consent immediately before action. Use only the custom app's fresh private
data; do not copy DEV/stable databases or provider credentials, share `/data`,
reselect HA's integration, or play audio. After checking the build identity,
Supervisor logs and ingress, stop only the custom app and restore DEV's recorded
running state; leave stable's pre-existing state and both data sets intact.

Stop before all live actions until explicitly confirmed. Provider migration,
Charlotte's audiobook setup, HA deployment and cutover remain separate work.

## Autoplay source filters

Optional filters are configured in **Settings → System → Player Queues → Autoplay**. Select account usernames, music sources to exclude or schedule, dates, timezone and seasonal spacing. Defaults are unchanged. The selected music sources are used directly; no playlists are needed. See the [configuration guide](https://github.com/DaFern/music-assistant-alarm-clock-server/blob/f6b0cce7f3e0288f96f34164c5739f691f0d5aa8/docs/autoplay-source-filters.md).

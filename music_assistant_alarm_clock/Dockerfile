FROM node:26.13.1-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS tools
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/frontend-build \
    && /opt/frontend-build/bin/python -m pip install --no-cache-dir setuptools==84.2.1 uv==0.13.9
COPY release211/prepare.py /recipe/

FROM tools AS server-overlay
COPY release211/server.patch release211/manifest.json /recipe/
RUN python3 /recipe/prepare.py server /overlay

FROM tools AS playback-frontend
COPY release211/frontend.patch release211/frontend.json /recipe/
RUN python3 /recipe/prepare.py frontend /source
WORKDIR /source
ENV NODE_OPTIONS=--max-old-space-size=3072 CI=true
RUN npm exec --yes --package=pnpm@11.8.0 -- pnpm install --frozen-lockfile --ignore-scripts \
    && npm exec --yes --package=pnpm@11.8.0 -- pnpm exec vitest run --maxWorkers=1 --reporter=json --outputFile=/source/vitest.json \
       tests/composables/playbackLibrary.test.ts tests/composables/playbackLibraryTransport.test.ts tests/layouts/PlayerTrackDetails.test.ts tests/views/EditConfig.test.ts tests/layouts/FamilyModeBtn.test.ts \
       tests/components/BottomNavigation.test.ts tests/layouts/Player.test.ts tests/layouts/PlayerBarGroupControl.test.ts \
       tests/components/TrackExplicit.test.ts tests/layouts/PlayerFullscreen.test.ts tests/layouts/QueueListItem.test.ts \
    && npm exec --yes --package=pnpm@11.8.0 -- pnpm build \
    && mkdir /wheel \
    && /opt/frontend-build/bin/python -c 'from setuptools.build_meta import build_wheel; build_wheel("/wheel")' \
    && python3 /recipe/prepare.py proof /wheel /source/vitest.json

FROM ghcr.io/music-assistant/server@sha256:bc5fc89e943cd4821ee8af1c810a426c95121d9021cc4d8c7fd1105463bf84cc
COPY release211/manifest.json release211/install.py /opt/alarmclock/
COPY --from=server-overlay /overlay/ /opt/alarmclock/overlay/
RUN /app/venv/bin/python -B /opt/alarmclock/install.py \
    && /app/venv/bin/python -m compileall -q -f /app/venv/lib/python*/site-packages/music_assistant \
    && rm -r /opt/alarmclock/overlay
COPY --from=playback-frontend /wheel/ /tmp/playback-profile-frontend/
COPY --from=playback-frontend /opt/frontend-build/bin/uv /tmp/playback-profile-frontend/uv
COPY playback_profile_frontend/install.py /tmp/playback-profile-frontend/
RUN /app/venv/bin/python -B /tmp/playback-profile-frontend/install.py \
    && mkdir -p /opt/playback-profile \
    && cp /tmp/playback-profile-frontend/BUILD_PROOF.json /opt/playback-profile/BUILD_PROOF.json \
    && rm -r /tmp/playback-profile-frontend

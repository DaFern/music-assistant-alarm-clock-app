FROM node:26.13.1-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS playback-frontend
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/frontend-build \
    && /opt/frontend-build/bin/python -m pip install --no-cache-dir setuptools==84.2.1 uv==0.13.9
COPY playback_profile_frontend/ /recipe/
ARG PLAYBACK_FRONTEND_TESTS=0
RUN /opt/frontend-build/bin/python /recipe/fetch.py /source \
    && if [ "$PLAYBACK_FRONTEND_TESTS" = "1" ]; then \
         /opt/frontend-build/bin/python /recipe/build_readiness.py /source --apply --test --build --output /wheel; \
       else \
         /opt/frontend-build/bin/python /recipe/build_readiness.py /source --apply --build --output /wheel; \
       fi

FROM ghcr.io/dafern/music-assistant-alarm-clock-server@sha256:2f4d49da3c8ec94093ce822fd7b6789367f26ae56e4432175d4e892a73200356
COPY install_alexa_recovery.py alexa_recovery_timeline.py /tmp/
RUN python /tmp/install_alexa_recovery.py && rm /tmp/install_alexa_recovery.py /tmp/alexa_recovery_timeline.py
COPY build_inputs/ /tmp/
RUN python -B /tmp/verify_build_inputs.py && rm /tmp/verify_build_inputs.py
COPY install_queue_modes.py /tmp/
RUN python /tmp/install_queue_modes.py && rm /tmp/install_queue_modes.py /tmp/alarm_commands.py.txt /tmp/test_commands.py.txt
COPY install_chapter_navigation.py /tmp/
COPY chapter_navigation /tmp/chapter_navigation/
RUN python -B /tmp/install_chapter_navigation.py && rm -r /tmp/chapter_navigation /tmp/install_chapter_navigation.py
COPY install_verified_stop.py /tmp/install_verified_stop.py
COPY verified_stop /tmp/verified_stop
RUN python -B /tmp/install_verified_stop.py && rm -r /tmp/verified_stop /tmp/install_verified_stop.py
COPY install_autoplay_source_filters.py /tmp/install_autoplay_source_filters.py
COPY autoplay_source_overlay /tmp/autoplay_source_overlay
RUN python -B /tmp/install_autoplay_source_filters.py && rm -r /tmp/install_autoplay_source_filters.py /tmp/autoplay_source_overlay
COPY install_alexa_lost_flow_state.py alexa_lost_flow_state.json /tmp/
RUN python -B /tmp/install_alexa_lost_flow_state.py && rm /tmp/install_alexa_lost_flow_state.py /tmp/alexa_lost_flow_state.json
COPY install_sleep_aware_replay.py /tmp/
RUN python -B /tmp/install_sleep_aware_replay.py && rm /tmp/install_sleep_aware_replay.py
COPY install_catalogue_reconciliation.py catalogue_reconciliation.json /tmp/
RUN python -B /tmp/install_catalogue_reconciliation.py && rm /tmp/install_catalogue_reconciliation.py /tmp/catalogue_reconciliation.json
COPY install_plex_connect_lifecycle.py plex_connect_lifecycle.json /tmp/
RUN python -B /tmp/install_plex_connect_lifecycle.py && rm /tmp/install_plex_connect_lifecycle.py /tmp/plex_connect_lifecycle.json
COPY install_playback_profile.py playback_profile.json /tmp/
RUN python -B /tmp/install_playback_profile.py && rm /tmp/install_playback_profile.py /tmp/playback_profile.json
COPY install_announcement_state.py /tmp/
COPY announcement_state /tmp/announcement_state/
RUN python -B /tmp/install_announcement_state.py && rm -r /tmp/install_announcement_state.py /tmp/announcement_state
COPY install_stream_state.py /tmp/
COPY stream_state /tmp/stream_state/
RUN python -B /tmp/install_stream_state.py && rm -r /tmp/install_stream_state.py /tmp/stream_state
COPY install_alexa_handoff.py /tmp/
COPY alexa_handoff /tmp/alexa_handoff/
RUN python -B /tmp/install_alexa_handoff.py && rm -r /tmp/install_alexa_handoff.py /tmp/alexa_handoff
COPY install_guarded_snooze.py guarded_snooze.json /tmp/
RUN python -B /tmp/install_guarded_snooze.py && rm /tmp/install_guarded_snooze.py /tmp/guarded_snooze.json
COPY --from=playback-frontend /wheel/ /tmp/playback-profile-frontend/
COPY --from=playback-frontend /opt/frontend-build/bin/uv /tmp/playback-profile-frontend/uv
COPY playback_profile_frontend/install.py /tmp/playback-profile-frontend/
RUN python -B /tmp/playback-profile-frontend/install.py \
    && mkdir -p /opt/playback-profile \
    && cp /tmp/playback-profile-frontend/BUILD_PROOF.json /opt/playback-profile/BUILD_PROOF.json \
    && rm -r /tmp/playback-profile-frontend

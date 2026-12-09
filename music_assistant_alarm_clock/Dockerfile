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

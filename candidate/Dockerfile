FROM ghcr.io/music-assistant/server@sha256:7a2c25e78ed47ee2752c6b6e0667e561f9c40195dd1f017d0adf20dedb7ad8e0
COPY overlay /opt/alarmclock/overlay
COPY install.py /opt/alarmclock/install.py
RUN /app/venv/bin/python /opt/alarmclock/install.py
LABEL org.opencontainers.image.title="MA – HA Alarm Clock" \
      org.opencontainers.image.source="https://github.com/DaFern/music-assistant-alarm-clock-app" \
       org.opencontainers.image.revision="4a57a28ee9b3b99ac9bd8e489f93440e640f0d70" \
      io.hass.name="MA – HA Alarm Clock" \
       io.hass.version="2.10.14-integration.1-base"

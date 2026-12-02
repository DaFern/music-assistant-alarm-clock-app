FROM ghcr.io/dafern/music-assistant-alarm-clock-server@sha256:2f4d49da3c8ec94093ce822fd7b6789367f26ae56e4432175d4e892a73200356
COPY install_alexa_recovery.py alexa_recovery_timeline.py /tmp/
RUN python /tmp/install_alexa_recovery.py && rm /tmp/install_alexa_recovery.py /tmp/alexa_recovery_timeline.py
ADD --checksum=sha256:9c6553d513d80b4729669395948187f5946a9774ac27d069786ec4296df59579 https://raw.githubusercontent.com/DaFern/HA-Alarm-Clock/9afed6a789f806eeb36e5a290145f85f77156993/prototypes/ma_one_shot/alarm_commands.py.txt /tmp/alarm_commands.py.txt
ADD --checksum=sha256:1d0ddefdbd2f0d995470dcb09efad7580f5c4f987e3921745d7736ef490aded0 https://raw.githubusercontent.com/DaFern/HA-Alarm-Clock/9afed6a789f806eeb36e5a290145f85f77156993/prototypes/ma_one_shot/test_commands.py.txt /tmp/test_commands.py.txt
COPY install_queue_modes.py /tmp/
RUN python /tmp/install_queue_modes.py && rm /tmp/install_queue_modes.py /tmp/alarm_commands.py.txt /tmp/test_commands.py.txt
COPY install_chapter_navigation.py /tmp/
COPY chapter_navigation /tmp/chapter_navigation/
RUN python -B /tmp/install_chapter_navigation.py && rm -r /tmp/chapter_navigation /tmp/install_chapter_navigation.py

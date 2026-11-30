FROM ghcr.io/dafern/music-assistant-alarm-clock-server@sha256:2f4d49da3c8ec94093ce822fd7b6789367f26ae56e4432175d4e892a73200356
COPY install_alexa_recovery.py alexa_recovery_timeline.py /tmp/
RUN python /tmp/install_alexa_recovery.py && rm /tmp/install_alexa_recovery.py /tmp/alexa_recovery_timeline.py
ADD --checksum=sha256:3cb767932dc77beb3cd3207057a890134f2030ad1aa8bdbc73cc124673c4a17b https://raw.githubusercontent.com/DaFern/HA-Alarm-Clock/9e03a2d3168d242e58c50765d72a791dfa451968/prototypes/ma_one_shot/alarm_commands.py.txt /tmp/alarm_commands.py.txt
ADD --checksum=sha256:1d0ddefdbd2f0d995470dcb09efad7580f5c4f987e3921745d7736ef490aded0 https://raw.githubusercontent.com/DaFern/HA-Alarm-Clock/9e03a2d3168d242e58c50765d72a791dfa451968/prototypes/ma_one_shot/test_commands.py.txt /tmp/test_commands.py.txt
COPY install_queue_modes.py /tmp/
RUN python /tmp/install_queue_modes.py && rm /tmp/install_queue_modes.py /tmp/alarm_commands.py.txt /tmp/test_commands.py.txt

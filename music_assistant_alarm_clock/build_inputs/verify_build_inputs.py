"""Validate the two vendored .6 build inputs before their installers use them."""
import hashlib
from pathlib import Path
EXPECTED = {'alarm_commands.py.txt': '9c6553d513d80b4729669395948187f5946a9774ac27d069786ec4296df59579', 'test_commands.py.txt': '1d0ddefdbd2f0d995470dcb09efad7580f5c4f987e3921745d7736ef490aded0'}
for name, expected in EXPECTED.items():
    if hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() != expected:
        raise RuntimeError("Vendored build input hash mismatch: " + name)

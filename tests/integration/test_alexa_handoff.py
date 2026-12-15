"""Run handoff race and exact-source release guards in the native image."""

from pathlib import Path
import unittest


def load_tests(_loader, _standard_tests, _pattern):
    directory = str(Path(__file__).resolve().parents[1] / "alexa_handoff")
    return unittest.TestLoader().discover(
        start_dir=directory, pattern="test*.py", top_level_dir=directory
    )

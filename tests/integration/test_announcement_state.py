"""Run announcement lifecycle and recipe guards in the existing native integration step."""

from pathlib import Path
import unittest


def load_tests(_loader, _standard_tests, _pattern):
    directory = str(Path(__file__).resolve().parents[1] / "announcement_state")
    return unittest.TestLoader().discover(
        start_dir=directory, pattern="test*.py", top_level_dir=directory
    )

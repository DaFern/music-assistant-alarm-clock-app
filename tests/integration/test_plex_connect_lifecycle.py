"""Run lifecycle guards/races through the unchanged native integration CI step."""

from pathlib import Path


def load_tests(loader, _standard_tests, _pattern):
    directory = str(Path(__file__).resolve().parents[1] / "plex_connect_lifecycle")
    return loader.discover(start_dir=directory, pattern="test*.py", top_level_dir=directory)

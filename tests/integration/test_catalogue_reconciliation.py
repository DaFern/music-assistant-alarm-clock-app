"""Run catalogue regressions through the existing native integration CI step."""

from pathlib import Path


def load_tests(loader, _standard_tests, _pattern):
    directory = str(Path(__file__).resolve().parents[1] / "catalogue_reconciliation")
    return loader.discover(
        start_dir=directory,
        pattern="test*.py",
        top_level_dir=directory,
    )

"""Run the exact source-commit lifecycle regressions in the built image."""

import asyncio
import hashlib
import inspect
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.py")


def run_case(function):
    return lambda: asyncio.run(function())


def load_tests(_loader, _standard_tests, _pattern):
    manifest = json.loads(
        (ROOT / "music_assistant_alarm_clock/release211/manifest.json").read_text()
    )
    if hashlib.sha256(CASES.read_bytes()).hexdigest() != manifest["plex_cases_sha256"]:
        raise AssertionError("Native lifecycle regressions differ from reviewed source")
    cases = runpy.run_path(str(CASES))
    return unittest.TestSuite(
        unittest.FunctionTestCase(run_case(function), description=name)
        for name, function in cases.items()
        if name.startswith("test_") and inspect.iscoroutinefunction(function)
    )

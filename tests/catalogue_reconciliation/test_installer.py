"""Reconstruct and verify the reviewed 2.11.1 overlay for this feature."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release211 import OverlayChecks


class InstalledOverlayTests(OverlayChecks, unittest.TestCase):
    modules = (
        "models/music_provider.py",
        "providers/plex/__init__.py",
        "providers/audiobookshelf/__init__.py",
    )

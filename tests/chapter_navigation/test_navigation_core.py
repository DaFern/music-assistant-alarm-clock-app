"""Reviewed pure chapter selection regressions against the installed core."""

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import unittest

from music_assistant.controllers.player_queues.chapter_navigation import NavigationError, Snapshot, number, plan, timeline

ROOT = Path(__file__).resolve().parent
FIXTURE = json.loads((ROOT / "fixtures/chamber.json").read_text())

def snapshot(**changes):
    values = dict(player_id="paired-speaker", queue_id="queue",
                  queue_item_id="item", media_uri=FIXTURE["media_uri"],
                  account_id="charlotte", authorized_account_id="charlotte",
                  generation="trusted-session-revision",
                  state="playing", active=True, media_type="audiobook",
                  position=14210, duration=FIXTURE["duration"],
                  chapters=tuple(deepcopy(FIXTURE["chapters"])))
    return Snapshot(**(values | changes))

class NumberTests(unittest.TestCase):
    def test_resolved_digits(self):
        self.assertEqual(number("9"), 9)

    def test_english_label(self):
        self.assertEqual(number("Nine"), 9)

    def test_hyphenated_label(self):
        self.assertEqual(number("Twenty-One"), 21)

    def test_compound_label(self):
        self.assertEqual(number("ninety nine"), 99)

    def test_reject_bad_number(self):
        for value in (True, False, 0, -1, 2001, 9.0, None, "nine or ten", "9.5", "", "first"):
            with self.subTest(value=value), self.assertRaises(NavigationError):
                number(value)

class TimelineTests(unittest.TestCase):
    def test_live_nine_is_not_metadata_index_nine(self):
        selected = plan(snapshot(), "number", 9)
        self.assertEqual(selected.chapter.start, 13732.514921)
        self.assertEqual(selected.position, 13733)
        self.assertEqual(selected.chapter.end, 15741.680907)

    def test_opening_and_closing_credits_not_numbered(self):
        self.assertEqual([c.number for c in timeline(snapshot().chapters, snapshot().duration)],
                         [1, 8, 9, 10])

    def test_next_within_current_book(self):
        self.assertEqual(plan(snapshot(), "next").chapter.number, 10)

    def test_previous_within_current_book(self):
        self.assertEqual(plan(snapshot(), "previous").chapter.number, 8)

    def test_exact_boundary_belongs_to_following_chapter(self):
        self.assertEqual(plan(snapshot(position=13732.514921), "next").chapter.number, 10)

    def test_next_does_not_use_five_second_early_tolerance(self):
        self.assertEqual(plan(snapshot(position=13731), "next").chapter.number, 9)

    def test_opening_credits_next_selects_one(self):
        self.assertEqual(plan(snapshot(position=10), "next").chapter.number, 1)

    def test_opening_credits_previous_rejected(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(position=10), "previous")

    def test_last_next_does_not_start_another_book(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(position=16000), "next")

    def test_first_previous_does_not_restart_or_change_book(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(position=100), "previous")

    def test_unknown_number_rejected(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(), "number", 99)

    def test_unnumbered_noncredit_not_guessed(self):
        rows = deepcopy(FIXTURE["chapters"])
        rows[3]["name"] = "The Writing on the Wall"
        with self.assertRaises(NavigationError):
            plan(snapshot(chapters=tuple(rows)), "number", 9)

    def test_duplicate_number_rejected(self):
        rows = deepcopy(FIXTURE["chapters"])
        rows[4]["name"] = "Chapter Nine - Duplicate"
        with self.assertRaises(NavigationError):
            plan(snapshot(chapters=tuple(rows)), "number", 9)

    def test_bad_timings_rejected(self):
        for value in (-1, float("nan"), float("inf"), None, True):
            rows = deepcopy(FIXTURE["chapters"])
            rows[3]["start"] = value
            with self.subTest(value=value), self.assertRaises(NavigationError):
                plan(snapshot(chapters=tuple(rows)), "number", 9)

    def test_overlapping_timings_rejected(self):
        rows = deepcopy(FIXTURE["chapters"])
        rows[3]["start"] = 13000
        with self.assertRaises(NavigationError):
            plan(snapshot(chapters=tuple(rows)), "number", 9)

    def test_out_of_order_rejected(self):
        rows = list(snapshot().chapters)[::-1]
        with self.assertRaises(NavigationError):
            plan(snapshot(chapters=tuple(rows)), "number", 9)

    def test_invalid_position_rejected(self):
        for value in (-1, float("nan"), 57630, True):
            with self.subTest(value=value), self.assertRaises(NavigationError):
                plan(snapshot(position=value), "next")

    def test_short_chapter_without_integer_seek_rejected(self):
        rows = ({"name": "Chapter One", "start": .1, "end": .2},)
        with self.assertRaises(NavigationError):
            plan(snapshot(chapters=rows, position=.15, duration=1), "number", 1)

    def test_music_idle_paused_inactive_rejected(self):
        for change in ({"media_type": "track"}, {"state": "paused"}, {"state": "idle"},
                       {"active": False}, {"media_uri": "library://track/3"}):
            with self.subTest(change=change), self.assertRaises(NavigationError):
                plan(snapshot(**change), "next")

    def test_digit_labels_supported(self):
        rows = ({"name": "Chapter 100: Example", "start": 0, "end": 20},)
        self.assertEqual(plan(snapshot(chapters=rows, duration=20, position=1),
                              "number", "100").chapter.number, 100)

    def test_hyphenated_chapter_label_not_misread_as_title_separator(self):
        rows = ({"name": "Chapter Twenty-One - Example", "start": 0, "end": 20},)
        self.assertEqual(plan(snapshot(chapters=rows, duration=20, position=1),
                              "number", 21).chapter.number, 21)

    def test_nbsp_in_live_label(self):
        rows = ({"name": "Chapter Nine -\u00a0Example", "start": 0, "end": 20},)
        self.assertEqual(plan(snapshot(chapters=rows, duration=20, position=1),
                              "number", 9).chapter.number, 9)

    def test_missing_account_rejected(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(account_id=""), "next")

    def test_preexisting_other_account_not_authorized(self):
        with self.assertRaises(NavigationError):
            plan(snapshot(account_id="daniel"), "next")

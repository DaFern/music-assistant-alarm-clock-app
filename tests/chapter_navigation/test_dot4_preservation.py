"""Keep the actual pinned .4 alarm/watchdog/Alexa fixes across the rebase."""

import ast
import hashlib
import inspect
import json
from pathlib import Path
import runpy
from types import SimpleNamespace as NS
import unittest

from music_assistant.controllers.player_queues.controller import PlayerQueuesController
from music_assistant_models.enums import PlaybackState

ROOT = Path(__file__).resolve().parents[2]


class PreservedDot4Tests(unittest.TestCase):
    def test_pinned_alarm_and_recovery_methods_after_rebase(self):
        manifest = json.loads((
            ROOT / "music_assistant_alarm_clock/chapter_navigation/manifest.json").read_text())
        # Layer .10 and the four .19 AST hashes from HA Alarm Clock 8b1bfa0
        # over the original .4 expectations; retain every other strict hash.
        update = runpy.run_path(str(
            ROOT / "music_assistant_alarm_clock/install_sleep_aware_replay.py"))
        expected_methods = {**manifest["preserved_methods"], **update["METHOD_UPDATES"]}
        expected_methods.update({
            "alarm_capabilities": "7683dc97cfac6e2032b5050c7e28e84f594e08dd0a58cf7e56c1b951ae78ef8c",
            "alarm_start": "2ea7166ab4dafe13ec8c05e1d56094b3af808b1c27394af0315bb7dd5475da79",
            "alarm_control": "e7e8f4683b1b409d77fb7df1a0a23d943b1137ddabcad9ae9749549777d28707",
            "_alarm_release": "47c1ba782ab4eddaaa2f73a4b9926d74efa38aa45d62d08199cdf10a5e3304f8",
        })
        release = json.loads((ROOT / "music_assistant_alarm_clock/release211/manifest.json").read_text())
        for name in ("recover_alexa_flow", "briefing_test_start", "alarm_capabilities",
                     "alarm_start", "alarm_volume"):
            expected_methods[name] = release["queue_methods"][name]
        for name, expected in expected_methods.items():
            with self.subTest(method=name):
                method = inspect.unwrap(getattr(PlayerQueuesController, name))
                source = inspect.getsource(method)
                node = ast.parse("class Installed:\n" + source).body[0].body[0]
                actual = hashlib.sha256(ast.dump(
                    node, include_attributes=False).encode()).hexdigest()
                self.assertEqual(actual, expected)

    def test_pause_serializes_with_chapter_mutations(self):
        source = inspect.getsource(inspect.unwrap(PlayerQueuesController.pause))
        node = ast.parse("class Installed:\n" + source).body[0].body[0]
        lock, = [stmt for stmt in node.body if isinstance(stmt, ast.AsyncWith)]
        self.assertEqual(ast.unparse(lock.items[0].context_expr),
                         "self.mass.players.get_group_and_player_lock(queue_id)")
        body = ast.unparse(lock)
        self.assertLess(body.index("chapters.note_action(queue_id)"), body.index("_handle_cmd_pause"))

    def fixture(self):
        clock = [0.0]
        segment = {}
        mixer = NS(alarm_segments={("q", "run"): segment}, clock=lambda: clock[0])
        queue = NS(state=PlaybackState.PLAYING, elapsed_time=0,
                   elapsed_time_last_updated=100_000)
        player = NS(state=NS(
            available=True, playback_state=PlaybackState.PLAYING,
            elapsed_time=0, elapsed_time_last_updated=100_000))
        data = NS(queue=queue, session_id="session")
        host = NS(_queue_data={"q": data}, mass=NS(
            streams=NS(audio=NS(briefings=mixer)),
            players=NS(get_player=lambda _: player)))
        check = lambda: PlayerQueuesController._alarm_stalled(host, "q", "run")
        return clock, segment, data, player, check

    def test_queue_clock_refresh_cannot_authorize_stall_recovery(self):
        clock, _, data, _, check = self.fixture()
        self.assertFalse(check())
        for tick in (10, 20, 30, 40):
            clock[0] = tick
            data.queue.elapsed_time_last_updated += 10
            self.assertFalse(check())

    def test_repeated_fresh_player_zero_reports_allow_stall_after_30_seconds(self):
        clock, _, _, player, check = self.fixture()
        self.assertFalse(check())
        clock[0] = 10
        player.state.elapsed_time_last_updated += 10
        self.assertFalse(check())
        clock[0] = 30
        player.state.elapsed_time_last_updated += 20
        self.assertTrue(check())

    def test_new_playback_session_resets_watchdog(self):
        clock, _, data, player, check = self.fixture()
        check()
        clock[0] = 10
        player.state.elapsed_time_last_updated += 10
        check()
        clock[0] = 30
        data.session_id = "new-session"
        player.state.elapsed_time_last_updated += 20
        self.assertFalse(check())

    def test_gap_in_player_reports_does_not_prove_continuous_stall(self):
        clock, _, _, player, check = self.fixture()
        check()
        clock[0] = 10
        player.state.elapsed_time_last_updated += 10
        check()
        clock[0] = 40
        player.state.elapsed_time_last_updated += 30
        self.assertFalse(check())

    def test_advancing_position_clears_zero_watch(self):
        clock, segment, data, player, check = self.fixture()
        check()
        clock[0] = 30
        data.queue.elapsed_time = 1
        player.state.elapsed_time = 1
        self.assertFalse(check())
        self.assertNotIn("zero_progress", segment)

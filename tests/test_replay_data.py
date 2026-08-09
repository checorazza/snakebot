import json
import tempfile
import unittest
from pathlib import Path

from gui.replay_data import load_turns, summarize


class LoadTurnsTest(unittest.TestCase):
    def test_extracts_only_received_your_turn_and_game_over_events(self):
        lines = [
            "< " + json.dumps({"event": "your_turn", "data": {"board": "1"}}),
            "> " + json.dumps({"action": "move", "data": {"direction": "left"}}),
            "< " + json.dumps({"event": "your_turn", "data": {"board": "2"}}),
            "> " + json.dumps({"action": "move", "data": {"direction": "up"}}),
            "< " + json.dumps({"event": "game_over", "data": {"board": "3", "winner": "me"}}),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "game_test.log"
            log_path.write_text("\n".join(lines) + "\n")

            turns = load_turns(log_path)

        self.assertEqual([event for event, _ in turns], ["your_turn", "your_turn", "game_over"])
        self.assertEqual([data["board"] for _, data in turns], ["1", "2", "3"])

    def test_empty_log_yields_no_turns(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "game_empty.log"
            log_path.write_text("")

            self.assertEqual(load_turns(log_path), [])


class SummarizeTest(unittest.TestCase):
    def test_finished_match_reports_winner_and_final_scores(self):
        lines = [
            "< "
            + json.dumps(
                {
                    "event": "your_turn",
                    "data": {"board": "1", "player_1": "Vibora", "player_2": "me", "score_1": 0, "score_2": 0},
                }
            ),
            "> " + json.dumps({"action": "move", "data": {"direction": "left"}}),
            "< "
            + json.dumps(
                {
                    "event": "game_over",
                    "data": {
                        "board": "2",
                        "player_1": "Vibora",
                        "player_2": "me",
                        "score_1": 1002,
                        "score_2": -499,
                        "winner": "Vibora",
                    },
                }
            ),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "game_finished.log"
            log_path.write_text("\n".join(lines) + "\n")

            info = summarize(log_path)

        self.assertEqual(info["turns"], 2)
        self.assertEqual(info["player_1"], "Vibora")
        self.assertEqual(info["player_2"], "me")
        self.assertEqual(info["score_1"], 1002)
        self.assertEqual(info["score_2"], -499)
        self.assertEqual(info["winner"], "Vibora")

    def test_unfinished_match_has_no_winner(self):
        lines = [
            "< "
            + json.dumps(
                {
                    "event": "your_turn",
                    "data": {"board": "1", "player_1": "Vibora", "player_2": "me", "score_1": 3, "score_2": 2},
                }
            ),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "game_unfinished.log"
            log_path.write_text("\n".join(lines) + "\n")

            info = summarize(log_path)

        self.assertIsNone(info["winner"])
        self.assertEqual(info["score_1"], 3)
        self.assertEqual(info["score_2"], 2)

    def test_empty_log_summary_has_no_winner(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "game_empty.log"
            log_path.write_text("")

            info = summarize(log_path)

        self.assertEqual(info["turns"], 0)
        self.assertIsNone(info["winner"])


if __name__ == "__main__":
    unittest.main()

import json
import os
import tempfile
import unittest
from unittest import mock

from history.game_history import GameHistory


class GameHistoryTest(unittest.TestCase):
    def test_write_creates_log_file_with_entries(self):
        history = GameHistory()
        history.log_event("g_1", {"event": "your_turn"})
        history.log_action("g_1", {"action": "move"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("g_1", player_1="Alice", player_2="Bob", winner="Alice")
                logged_files = os.listdir("logs")
                with open(os.path.join("logs", logged_files[0])) as f:
                    lines = f.read().splitlines()
            finally:
                os.chdir(cwd)

        self.assertEqual(lines[0], "< " + json.dumps({"event": "your_turn"}))
        self.assertEqual(lines[1], "> " + json.dumps({"action": "move"}))

    def test_filename_includes_player_names_and_winner(self):
        history = GameHistory()
        history.log_event("abcdefgh-1234", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("abcdefgh-1234", player_1="Alice", player_2="Bob", winner="Alice")
                logged_files = os.listdir("logs")
            finally:
                os.chdir(cwd)

        self.assertEqual(logged_files, ["game_Alice_vs_Bob_winner-Alice_abcdefgh.log"])

    def test_filename_sanitizes_unsafe_characters_and_handles_missing_winner(self):
        history = GameHistory()
        history.log_event("abcdefgh-1234", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("abcdefgh-1234", player_1="Weird/Name:1", player_2="Bob Two", winner=None)
                logged_files = os.listdir("logs")
            finally:
                os.chdir(cwd)

        self.assertEqual(logged_files, ["game_Weird_Name_1_vs_Bob_Two_winner-unknown_abcdefgh.log"])

    def test_rematch_between_the_same_players_does_not_overwrite_the_previous_log(self):
        history = GameHistory()
        history.log_event("first-game-id", {"event": "your_turn", "n": 1})
        history.log_event("second-game-id", {"event": "your_turn", "n": 2})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("first-game-id", player_1="Alice", player_2="Bob", winner="Alice")
                history.write("second-game-id", player_1="Alice", player_2="Bob", winner="Alice")
                logged_files = sorted(os.listdir("logs"))
            finally:
                os.chdir(cwd)

        self.assertEqual(len(logged_files), 2)

    def test_write_failure_is_logged_and_does_not_raise(self):
        history = GameHistory()
        history.log_event("g_1", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                with mock.patch("builtins.open", side_effect=OSError("disk full")):
                    history.write("g_1", player_1="Alice", player_2="Bob", winner="Alice")
            finally:
                os.chdir(cwd)
        # Reaching here without an exception is the point of the test.


if __name__ == "__main__":
    unittest.main()

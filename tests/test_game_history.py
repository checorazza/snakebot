import json
import os
import tempfile
import unittest
from unittest import mock

from history.game_history import GameHistory, clear_logs

OUR_USERNAMES = frozenset({"mibot", "mibotdos"})


class GameHistoryTest(unittest.TestCase):
    def test_write_creates_log_file_with_entries(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("g_1", {"event": "your_turn"})
        history.log_action("g_1", {"action": "move"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("g_1", player_1="Alice", player_2="Bob", winner="mibot")
                logged_files = os.listdir("logs")
                with open(os.path.join("logs", logged_files[0])) as f:
                    lines = f.read().splitlines()
            finally:
                os.chdir(cwd)

        self.assertEqual(lines[0], "< " + json.dumps({"event": "your_turn"}))
        self.assertEqual(lines[1], "> " + json.dumps({"action": "move"}))

    def test_filename_includes_player_names_and_winner(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("abcdefgh-1234", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("abcdefgh-1234", player_1="Alice", player_2="Bob", winner="Alice")
                logged_files = os.listdir(os.path.join("logs", "training data"))
            finally:
                os.chdir(cwd)

        self.assertEqual(logged_files, ["game_Alice_vs_Bob_winner-Alice_abcdefgh.log"])

    def test_filename_sanitizes_unsafe_characters(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("abcdefgh-1234", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write(
                    "abcdefgh-1234",
                    player_1="Weird/Name:1",
                    player_2="Bob Two",
                    winner="mibot",
                )
                logged_files = os.listdir("logs")
            finally:
                os.chdir(cwd)

        self.assertEqual(
            logged_files,
            ["game_Weird_Name_1_vs_Bob_Two_winner-mibot_abcdefgh.log"],
        )

    def test_missing_winner_is_labeled_unknown(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("abcdefgh-1234", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("abcdefgh-1234", player_1="Alice", player_2="Bob", winner=None)
                logged_files = os.listdir(os.path.join("logs", "aborted"))
            finally:
                os.chdir(cwd)

        self.assertEqual(logged_files, ["game_Alice_vs_Bob_winner-unknown_abcdefgh.log"])

    def test_rematch_between_the_same_players_does_not_overwrite_the_previous_log(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("first-game-id", {"event": "your_turn", "n": 1})
        history.log_event("second-game-id", {"event": "your_turn", "n": 2})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("first-game-id", player_1="Alice", player_2="Bob", winner="mibot")
                history.write("second-game-id", player_1="Alice", player_2="Bob", winner="mibot")
                logged_files = sorted(os.listdir("logs"))
            finally:
                os.chdir(cwd)

        self.assertEqual(len(logged_files), 2)

    def test_write_failure_is_logged_and_does_not_raise(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("g_1", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                with mock.patch("builtins.open", side_effect=OSError("disk full")):
                    history.write("g_1", player_1="Alice", player_2="Bob", winner="mibot")
            finally:
                os.chdir(cwd)
        # Reaching here without an exception is the point of the test.

    def test_a_win_for_one_of_our_usernames_is_saved_directly_in_logs(self):
        for our_name in OUR_USERNAMES:
            with self.subTest(winner=our_name):
                history = GameHistory(our_usernames=OUR_USERNAMES)
                history.log_event("game-id", {"event": "your_turn"})

                cwd = os.getcwd()
                with tempfile.TemporaryDirectory() as tmp_dir:
                    os.chdir(tmp_dir)
                    try:
                        history.write("game-id", player_1="X", player_2="Y", winner=our_name)
                        top_level_files = [
                            f for f in os.listdir("logs") if os.path.isfile(os.path.join("logs", f))
                        ]
                        training_data_exists = os.path.isdir(os.path.join("logs", "training data"))
                    finally:
                        os.chdir(cwd)

                self.assertEqual(len(top_level_files), 1)
                self.assertFalse(training_data_exists)

    def test_a_real_defeat_or_tie_is_saved_under_training_data(self):
        # A finished game that we did not win: the opponent won, or it was
        # a tie. Either way it is evidence about how the bot plays, so it
        # belongs with the material kept for analysis.
        for winner in ("Cobra", "tie"):
            with self.subTest(winner=winner):
                history = GameHistory(our_usernames=OUR_USERNAMES)
                history.log_event("game-id", {"event": "your_turn"})

                cwd = os.getcwd()
                with tempfile.TemporaryDirectory() as tmp_dir:
                    os.chdir(tmp_dir)
                    try:
                        history.write(
                            "game-id", player_1="mibot", player_2="Cobra", winner=winner
                        )
                        top_level_files = [
                            f for f in os.listdir("logs") if os.path.isfile(os.path.join("logs", f))
                        ]
                        training_data_files = os.listdir(os.path.join("logs", "training data"))
                    finally:
                        os.chdir(cwd)

                self.assertEqual(top_level_files, [])
                self.assertEqual(len(training_data_files), 1)

    def test_a_game_with_no_winner_is_filed_apart_from_real_defeats(self):
        """An abandoned game is not a loss.

        The server ends a game with no winner when it never finished --
        the connection dropped, or it gave up on the match. Filing those
        with real defeats poisoned the folder they are studied from: one
        28-game session left 17 aborts among 20 "losses", and read as
        defeats they suggested the bot was dying around turn 7 when it had
        answered every turn and was still alive on every final board.
        """
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("game-id", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("game-id", player_1="Alice", player_2="Bob", winner=None)
                aborted = os.listdir(os.path.join("logs", "aborted"))
                training_data = os.path.isdir(os.path.join("logs", "training data"))
            finally:
                os.chdir(cwd)

        self.assertEqual(len(aborted), 1)
        self.assertFalse(training_data, "an abort must not land with the real defeats")

    def test_without_configured_usernames_everything_goes_to_training_data(self):
        # No our_usernames passed at all -- nothing can ever be recognized
        # as one of "our" wins, so even a plausible-looking winner name is
        # treated the same as an opponent win.
        history = GameHistory()
        history.log_event("game-id", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write(
                    "game-id", player_1="mibot", player_2="Cobra", winner="mibot"
                )
                top_level_files = [
                    f for f in os.listdir("logs") if os.path.isfile(os.path.join("logs", f))
                ]
                training_data_files = os.listdir(os.path.join("logs", "training data"))
            finally:
                os.chdir(cwd)

        self.assertEqual(top_level_files, [])
        self.assertEqual(len(training_data_files), 1)


class ClearLogsTest(unittest.TestCase):
    def test_deletes_files_in_both_logs_and_training_data_and_returns_the_count(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("win-game", {"event": "your_turn"})
        history.log_event("loss-game", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("win-game", player_1="X", player_2="Y", winner="mibot")
                history.write("loss-game", player_1="X", player_2="Y", winner="Y")

                removed = clear_logs()

                top_level_files = [
                    f for f in os.listdir("logs") if os.path.isfile(os.path.join("logs", f))
                ]
                training_data_files = os.listdir(os.path.join("logs", "training data"))
            finally:
                os.chdir(cwd)

        self.assertEqual(removed, 2)
        self.assertEqual(top_level_files, [])
        self.assertEqual(training_data_files, [])

    def test_returns_zero_when_the_logs_directory_does_not_exist(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                removed = clear_logs()
            finally:
                os.chdir(cwd)

        self.assertEqual(removed, 0)

    def test_a_file_that_cannot_be_deleted_is_skipped_not_fatal(self):
        history = GameHistory(our_usernames=OUR_USERNAMES)
        history.log_event("g_1", {"event": "your_turn"})
        history.log_event("g_2", {"event": "your_turn"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("g_1", player_1="X", player_2="Y", winner="mibot")
                history.write("g_2", player_1="X", player_2="Y", winner="mibot")

                with mock.patch("pathlib.Path.unlink", side_effect=OSError("locked")):
                    removed = clear_logs()

                remaining = os.listdir("logs")
            finally:
                os.chdir(cwd)

        self.assertEqual(removed, 0)
        self.assertEqual(len(remaining), 2)


if __name__ == "__main__":
    unittest.main()

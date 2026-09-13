import io
import logging
import os
import unittest
from unittest import mock

import main
from client.protocol import Event
from gui.scoreboard import CLEAR_TO_END_OF_SCREEN, CURSOR_UP, Scoreboard

ERASE_ONE = CURSOR_UP.format(1) + CLEAR_TO_END_OF_SCREEN


class Terminal(io.StringIO):
    def isatty(self):
        return True


class StatusReporterTest(unittest.TestCase):
    """The terminal shows one line per game: rewritten while it runs,
    logged for good when it ends."""

    def setUp(self):
        patcher = mock.patch(
            "gui.scoreboard.shutil.get_terminal_size", return_value=os.terminal_size((120, 24))
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.stream = Terminal()
        self.scoreboard = Scoreboard(self.stream)
        self.scoreboard.setFormatter(logging.Formatter("%(message)s"))
        self.report = main._status_reporter(
            window=None, scoreboard=self.scoreboard, our_usernames=frozenset({"mibotdos"})
        )
        self.turn = {
            "game_id": "g_1",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "remaining_moves": 295,
        }
        self.over = {**self.turn, "score_1": 1003, "score_2": -498, "remaining_moves": 0, "winner": "Vibora"}

    def test_turns_rewrite_the_games_line_and_the_result_is_logged_once(self):
        with self.assertLogs("main", level="INFO") as logs:
            self.report(Event.YOUR_TURN, self.turn)
            self.report(Event.YOUR_TURN, {**self.turn, "score_2": 3, "remaining_moves": 293})
            self.report(Event.GAME_OVER, self.over)

        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["LOSS     mibotdos: -498   Vibora: 1003"],
        )
        self.assertEqual(
            self.stream.getvalue(),
            "         mibotdos: 2   Vibora: 3   (moves left: 295)\n"
            + ERASE_ONE + "         mibotdos: 3   Vibora: 3   (moves left: 293)\n"
            + ERASE_ONE,
        )

    def test_the_result_line_scrolls_above_the_games_still_running(self):
        other = {**self.turn, "game_id": "g_2", "score_2": 7, "remaining_moves": 100}
        logger = logging.getLogger("main")
        logger.addHandler(self.scoreboard)
        self.addCleanup(logger.removeHandler, self.scoreboard)
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.INFO)

        self.report(Event.YOUR_TURN, self.turn)
        self.report(Event.YOUR_TURN, other)
        self.report(Event.GAME_OVER, self.over)

        self.assertTrue(
            self.stream.getvalue().endswith(
                "LOSS     mibotdos: -498   Vibora: 1003\n"
                "         mibotdos: 7   Vibora: 3   (moves left: 100)\n"
            ),
            self.stream.getvalue(),
        )


if __name__ == "__main__":
    unittest.main()

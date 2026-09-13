import io
import logging
import os
import unittest
from unittest import mock

from gui.scoreboard import CLEAR_TO_END_OF_SCREEN, CURSOR_UP, Scoreboard

ERASE_ONE = CURSOR_UP.format(1) + CLEAR_TO_END_OF_SCREEN
ERASE_TWO = CURSOR_UP.format(2) + CLEAR_TO_END_OF_SCREEN


class Terminal(io.StringIO):
    """What a real console looks like to the handler: a stream that says
    it's a tty."""

    def isatty(self):
        return True


def _make(stream, fmt="%(message)s"):
    scoreboard = Scoreboard(stream)
    scoreboard.setFormatter(logging.Formatter(fmt))
    return scoreboard


def _record(message):
    return logging.LogRecord("test", logging.INFO, __file__, 0, message, None, None)


class ScoreboardOnATerminalTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch(
            "gui.scoreboard.shutil.get_terminal_size", return_value=os.terminal_size((80, 24))
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.stream = Terminal()
        self.scoreboard = _make(self.stream)

    def test_a_games_line_is_drawn_and_then_rewritten_in_place(self):
        self.scoreboard.update("g_1", "turn 1")
        self.scoreboard.update("g_1", "turn 2")

        self.assertEqual(self.stream.getvalue(), "turn 1\n" + ERASE_ONE + "turn 2\n")

    def test_concurrent_games_each_keep_their_own_line(self):
        self.scoreboard.update("g_1", "first")
        self.scoreboard.update("g_2", "second")
        self.scoreboard.update("g_1", "first again")

        self.assertEqual(
            self.stream.getvalue(),
            "first\n"
            + ERASE_ONE + "first\nsecond\n"
            + ERASE_TWO + "first again\nsecond\n",
        )

    def test_a_log_record_scrolls_above_the_block(self):
        self.scoreboard.update("g_1", "playing")
        self.scoreboard.handle(_record("saved a log"))

        self.assertEqual(self.stream.getvalue(), "playing\n" + ERASE_ONE + "saved a log\nplaying\n")

    def test_removing_a_game_takes_its_line_off_the_block(self):
        self.scoreboard.update("g_1", "first")
        self.scoreboard.update("g_2", "second")
        self.scoreboard.remove("g_1")

        self.assertTrue(self.stream.getvalue().endswith(ERASE_TWO + "second\n"))

    def test_removing_the_last_game_leaves_nothing_drawn(self):
        self.scoreboard.update("g_1", "playing")
        self.scoreboard.remove("g_1")
        self.scoreboard.handle(_record("done"))

        self.assertEqual(self.stream.getvalue(), "playing\n" + ERASE_ONE + "done\n")

    def test_removing_an_unknown_game_is_harmless(self):
        self.scoreboard.remove("never seen")

        self.assertEqual(self.stream.getvalue(), "")

    def test_a_live_line_is_dressed_by_the_formatter_like_a_record(self):
        scoreboard = _make(Terminal(), fmt="[%(levelname)s] %(message)s")

        scoreboard.update("g_1", "playing")

        self.assertEqual(scoreboard.stream.getvalue(), "[INFO] playing\n")

    def test_a_live_line_never_wraps(self):
        # A wrapped line takes two rows and the cursor-up count would be
        # one short, so the line is cut to the terminal's width.
        with mock.patch(
            "gui.scoreboard.shutil.get_terminal_size", return_value=os.terminal_size((10, 24))
        ):
            self.scoreboard.update("g_1", "x" * 30)

        self.assertEqual(self.stream.getvalue(), "x" * 9 + "\n")


class ScoreboardOffATerminalTest(unittest.TestCase):
    """Output redirected to a file: no escape sequences, no live block."""

    def test_only_records_are_written(self):
        stream = io.StringIO()
        scoreboard = _make(stream)

        scoreboard.update("g_1", "playing")
        scoreboard.handle(_record("saved a log"))
        scoreboard.remove("g_1")

        self.assertEqual(stream.getvalue(), "saved a log\n")

    def test_a_stream_without_isatty_counts_as_not_a_terminal(self):
        class Bare:
            def write(self, text):
                pass

            def flush(self):
                pass

        scoreboard = Scoreboard(Bare())

        scoreboard.update("g_1", "playing")  # just shouldn't raise


if __name__ == "__main__":
    unittest.main()

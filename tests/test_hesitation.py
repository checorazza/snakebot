"""The opponent's stalling, and the window's -- see game/hesitation.py."""
import unittest

from game.board import Board
from game.hesitation import STANDOFF_TURNS, OpponentWatch


def _row(content: str, width: int = 9) -> str:
    return "|" + content.ljust(width) + "|"


def _board(*rows: str) -> Board:
    return Board.parse("\n".join(_row(r) for r in rows))


# A window 1-5 with the edible 1 at (1, 4). A is far away across the
# board; B sits two steps from the 1 ...
CAMPING = _board("A    B   ", "    1    ", "2 3 4 5  ")
# ... or three, just out of reach ...
FURTHER = _board("A     B  ", "    1    ", "2 3 4 5  ")
# ... or seven, hovering.
HOVERING = _board("A        ", "    1   B", "2 3 4 5  ")
# Somebody took the 1: the window is 2-6 now and the 2 is the prize.
MOVED_ON = _board("A     B  ", "         ", "2 3 4 5 6")


def _delays(watch: OpponentWatch, boards: list, side: str = "A") -> list[int]:
    """`their_delay` after each board in turn."""
    return [watch.observe("g", board, side).their_delay for board in boards]


class WithinReachTest(unittest.TestCase):
    def test_the_first_sighting_counts_nothing(self):
        self.assertEqual(OpponentWatch().observe("g", CAMPING, "A").their_delay, 0)

    def test_each_turn_spent_within_reach_of_the_same_digit_adds_one(self):
        self.assertEqual(_delays(OpponentWatch(), [CAMPING] * 4), [0, 1, 2, 3])

    def test_a_turn_spent_out_of_reach_says_nothing(self):
        # Out of reach, then arriving, then still: only the still turns
        # beside the digit count.
        self.assertEqual(_delays(OpponentWatch(), [FURTHER, FURTHER, CAMPING, CAMPING]), [0, 0, 0, 1])

    def test_the_count_starts_over_when_the_window_moves(self):
        watch = OpponentWatch()
        _delays(watch, [CAMPING] * 4)

        self.assertEqual(watch.observe("g", MOVED_ON, "A").their_delay, 0)

    def test_games_are_followed_separately(self):
        watch = OpponentWatch()
        _delays(watch, [CAMPING] * 3)

        self.assertEqual(watch.observe("two", CAMPING, "A").their_delay, 0)
        self.assertEqual(watch.observe("g", CAMPING, "A").their_delay, 3)

    def test_forgetting_a_game_starts_it_over(self):
        watch = OpponentWatch()
        _delays(watch, [CAMPING] * 3)
        watch.forget("g")

        self.assertEqual(watch.observe("g", CAMPING, "A").their_delay, 0)

    def test_it_is_the_opponent_being_watched_not_us(self):
        # Seen from B's side, the snake beside the 1 is B itself and A is
        # the far one: nothing to count.
        self.assertEqual(_delays(OpponentWatch(), [CAMPING] * 3, side="B"), [0, 0, 0])

    def test_a_board_without_an_opponent_counts_nothing(self):
        alone = _board("A        ", "    1    ", "2 3 4 5  ")

        self.assertEqual(_delays(OpponentWatch(), [alone] * 3), [0, 0, 0])


def _delays_behind(watch: OpponentWatch, boards: list) -> list[int]:
    return [watch.observe("g", board, "A", behind=True).their_delay for board in boards]


class StandoffTest(unittest.TestCase):
    """An opponent hovering far from the digit is never within reach, but
    a window that has stood still for `STANDOFF_TURNS` says the same
    thing: nobody is going for it. It counts only while we trail on
    points -- a standoff we are drawing or winning is worth keeping."""

    def test_a_long_standoff_counts_as_stalling_wherever_they_hover(self):
        delays = _delays_behind(OpponentWatch(), [HOVERING] * (STANDOFF_TURNS + 3))

        self.assertEqual(delays[:STANDOFF_TURNS + 1], [0] * (STANDOFF_TURNS + 1))
        self.assertEqual(delays[-2:], [1, 2])

    def test_a_standoff_we_are_not_losing_is_left_alone(self):
        delays = _delays(OpponentWatch(), [HOVERING] * (STANDOFF_TURNS + 3))

        self.assertEqual(delays, [0] * (STANDOFF_TURNS + 3))

    def test_the_standoff_count_starts_over_when_the_window_moves(self):
        watch = OpponentWatch()
        _delays_behind(watch, [HOVERING] * (STANDOFF_TURNS + 3))

        self.assertEqual(watch.observe("g", MOVED_ON, "A", behind=True).their_delay, 0)

    def test_camping_beside_the_digit_counts_from_the_first_still_turn(self):
        # Both signals run; the larger one is reported.
        delays = _delays_behind(OpponentWatch(), [CAMPING] * (STANDOFF_TURNS + 3))

        self.assertEqual(delays[-1], STANDOFF_TURNS + 2)

    def test_camping_counts_whether_or_not_we_are_behind(self):
        self.assertEqual(_delays(OpponentWatch(), [CAMPING] * 4), [0, 1, 2, 3])

    def test_since_bite_is_reported_too(self):
        watch = OpponentWatch()

        counts = [watch.observe("g", board, "A").since_bite for board in (HOVERING, FURTHER, CAMPING, MOVED_ON)]

        self.assertEqual(counts, [0, 1, 2, 0])


if __name__ == "__main__":
    unittest.main()

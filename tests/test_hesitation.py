"""The opponent's stalling beside the edible digit -- see game/hesitation.py."""
import unittest

from game.board import Board
from game.hesitation import OpponentWatch


def _row(content: str, width: int = 9) -> str:
    return "|" + content.ljust(width) + "|"


def _board(*rows: str) -> Board:
    return Board.parse("\n".join(_row(r) for r in rows))


# A window 1-5 with the edible 1 at (1, 4). B sits two steps from it; A
# is far away across the board.
CAMPING = _board("A    B   ", "    1    ", "2 3 4 5  ")
# The same board with B a step further off, three from the 1.
APPROACHING = _board("A     B  ", "    1    ", "2 3 4 5  ")
# Somebody took the 1: the window is 2-6 now and the 2 is the prize.
MOVED_ON = _board("A     B  ", "         ", "2 3 4 5 6")


class StalledTurnsTest(unittest.TestCase):
    def test_the_first_sighting_counts_nothing(self):
        self.assertEqual(OpponentWatch().stalled_turns("g", CAMPING, "A"), 0)

    def test_each_turn_spent_within_reach_of_the_same_digit_adds_one(self):
        watch = OpponentWatch()
        watch.stalled_turns("g", CAMPING, "A")

        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 1)
        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 2)
        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 3)

    def test_a_turn_spent_out_of_reach_says_nothing(self):
        watch = OpponentWatch()
        watch.stalled_turns("g", APPROACHING, "A")

        self.assertEqual(watch.stalled_turns("g", APPROACHING, "A"), 0)
        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 0)  # only just arrived
        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 1)

    def test_the_count_starts_over_when_the_window_moves(self):
        watch = OpponentWatch()
        for _ in range(4):
            watch.stalled_turns("g", CAMPING, "A")

        self.assertEqual(watch.stalled_turns("g", MOVED_ON, "A"), 0)

    def test_games_are_followed_separately(self):
        watch = OpponentWatch()
        watch.stalled_turns("one", CAMPING, "A")
        watch.stalled_turns("one", CAMPING, "A")

        self.assertEqual(watch.stalled_turns("two", CAMPING, "A"), 0)
        self.assertEqual(watch.stalled_turns("one", CAMPING, "A"), 2)

    def test_forgetting_a_game_starts_it_over(self):
        watch = OpponentWatch()
        watch.stalled_turns("g", CAMPING, "A")
        watch.stalled_turns("g", CAMPING, "A")
        watch.forget("g")

        self.assertEqual(watch.stalled_turns("g", CAMPING, "A"), 0)

    def test_it_is_the_opponent_being_watched_not_us(self):
        # Seen from B's side, the snake beside the 1 is B itself and A is
        # the far one: nothing to count.
        watch = OpponentWatch()
        watch.stalled_turns("g", CAMPING, "B")

        self.assertEqual(watch.stalled_turns("g", CAMPING, "B"), 0)

    def test_a_board_without_an_opponent_counts_nothing(self):
        alone = _board("A        ", "    1    ", "2 3 4 5  ")
        watch = OpponentWatch()
        watch.stalled_turns("g", alone, "A")

        self.assertEqual(watch.stalled_turns("g", alone, "A"), 0)


if __name__ == "__main__":
    unittest.main()

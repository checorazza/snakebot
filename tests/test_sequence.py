"""The numbered-food rule, as read off 26 logged matches: five
consecutive digits on the board, one shared cycle, and the edible digit
written on the board every turn."""
import unittest

from game.board import Board
from game.sequence import (
    FIRST_MULTIPLIER,
    FIRST_WANTED,
    MULTIPLIER_POINTS,
    WRONG_DIGIT,
    after_pickup,
    after_eating,
    edible,
    following,
    score_for,
    wanted_from,
    window_start,
)


class FollowingTest(unittest.TestCase):
    def test_each_digit_is_followed_by_the_next_one_up(self):
        self.assertEqual([following(d) for d in range(1, 9)], list(range(2, 10)))

    def test_nine_wraps_back_round_to_one(self):
        self.assertEqual(following(9), 1)


class WindowStartTest(unittest.TestCase):
    """Every logged board holds five consecutive digits; the one that runs
    starts at is the one that may be eaten."""

    def test_finds_the_start_of_a_plain_run(self):
        self.assertEqual(window_start({1, 2, 3, 4, 5}), 1)
        self.assertEqual(window_start({4, 5, 6, 7, 8}), 4)

    def test_finds_the_start_of_a_run_that_wraps_round_nine(self):
        self.assertEqual(window_start({6, 7, 8, 9, 1}), 6)
        self.assertEqual(window_start({8, 9, 1, 2, 3}), 8)
        self.assertEqual(window_start({9, 1, 2, 3, 4}), 9)

    def test_a_set_that_is_not_five_consecutive_has_no_start(self):
        self.assertIsNone(window_start({1, 2, 3, 4, 6}))
        self.assertIsNone(window_start({1, 2, 3}))
        self.assertIsNone(window_start(set()))


class WantedFromTest(unittest.TestCase):
    def test_reads_the_edible_digit_off_the_board(self):
        board = Board.parse("|4 5 6 7 8|\n|    A    |")

        self.assertEqual(wanted_from(board), 4)

    def test_reads_a_run_that_wraps(self):
        board = Board.parse("|8 9 1 2 3|\n|    A    |")

        self.assertEqual(wanted_from(board), 8)

    def test_a_board_that_is_not_a_run_falls_back_rather_than_raising(self):
        # Nothing logged looks like this, but a half-parsed board mustn't
        # take the bot down.
        board = Board.parse("|1 1 1|\n|  A  |")

        self.assertEqual(wanted_from(board), FIRST_WANTED)


class ScoreForTest(unittest.TestCase):
    def test_the_wanted_digit_pays_a_hundred_times_itself(self):
        self.assertEqual(score_for(7, wanted=7), 700)
        self.assertEqual(score_for(1, wanted=1), 100)

    def test_any_other_digit_costs_five_hundred(self):
        self.assertEqual(score_for(9, wanted=1), WRONG_DIGIT)
        self.assertEqual(score_for(1, wanted=2), WRONG_DIGIT)

    def test_a_nine_is_worth_nine_times_a_one(self):
        self.assertEqual(score_for(9, wanted=9), 9 * score_for(1, wanted=1))


class MultiplierTest(unittest.TestCase):
    """A pickup pays a flat 50 and buys a step of multiplier; the
    multiplier applies to food and to nothing else."""

    def test_a_correct_digit_is_multiplied(self):
        self.assertEqual(score_for(9, wanted=9, multiplier=3), 2700)
        self.assertEqual(score_for(1, wanted=1, multiplier=7), 700)

    def test_a_wrong_digit_costs_the_same_however_high_it_is(self):
        self.assertEqual(score_for(4, wanted=9, multiplier=9), WRONG_DIGIT)

    def test_scoring_without_a_multiplier_is_scoring_at_one(self):
        self.assertEqual(score_for(6, wanted=6), score_for(6, wanted=6, multiplier=FIRST_MULTIPLIER))

    def test_a_pickup_moves_the_multiplier_one_step(self):
        self.assertEqual(after_pickup(FIRST_MULTIPLIER), 2)
        self.assertEqual(after_pickup(9), 10)

    def test_the_pickup_itself_pays_a_flat_fifty(self):
        self.assertEqual(MULTIPLIER_POINTS, 50)


class AfterEatingTest(unittest.TestCase):
    def test_taking_the_wanted_digit_moves_the_cycle_on(self):
        self.assertEqual(after_eating(4, wanted=4), 5)

    def test_taking_the_wanted_nine_wraps(self):
        self.assertEqual(after_eating(9, wanted=9), 1)

    def test_a_wrong_bite_leaves_the_target_exactly_where_it_was(self):
        # A fine, not a move through the cycle -- and it doesn't even
        # clear the piece: the same value reappears elsewhere.
        self.assertEqual(after_eating(6, wanted=2), 2)
        self.assertEqual(after_eating(1, wanted=2), 2)


class EdibleTest(unittest.TestCase):
    def test_finds_the_one_digit_that_may_be_eaten(self):
        board = Board.parse("|1 2 3 4 5|\n|    A    |")

        self.assertEqual(edible(board, 1), [(0, 0)])

    def test_finds_nothing_when_that_digit_is_not_on_the_board(self):
        board = Board.parse("|1 2 3 4 5|\n|    A    |")

        self.assertEqual(edible(board, 7), [])


if __name__ == "__main__":
    unittest.main()

"""The numbered-food rule: which digit may be eaten, what it pays, and
how the bot knows where in the cycle a game is."""
import unittest

from game.board import Board
from game.sequence import (
    FIRST_WANTED,
    WRONG_DIGIT,
    SequenceTracker,
    after_eating,
    declared_wanted,
    edible,
    following,
    score_for,
)
from game.state import TurnState


def _state(board: str, side: str = "A", game_id: str = "g", score_1=0, score_2=0, **extra):
    data = {
        "game_id": game_id, "turn_token": "t", "board": board, "side": side,
        "score_1": score_1, "score_2": score_2, "remaining_moves": 300,
    }
    data.update(extra)
    return TurnState.from_event_data(data)


class FollowingTest(unittest.TestCase):
    def test_each_digit_is_followed_by_the_next_one_up(self):
        self.assertEqual([following(d) for d in range(1, 9)], list(range(2, 10)))

    def test_nine_wraps_back_round_to_one(self):
        self.assertEqual(following(9), 1)


class ScoreForTest(unittest.TestCase):
    def test_the_wanted_digit_pays_a_hundred_times_itself(self):
        self.assertEqual(score_for(7, wanted=7), 700)
        self.assertEqual(score_for(1, wanted=1), 100)

    def test_any_other_digit_costs_five_hundred(self):
        self.assertEqual(score_for(9, wanted=1), WRONG_DIGIT)
        self.assertEqual(score_for(1, wanted=2), WRONG_DIGIT)

    def test_a_nine_is_worth_nine_times_a_one(self):
        # Which digit is wanted isn't ours to choose, but it does say how
        # much a given turn of the cycle is worth chasing.
        self.assertEqual(score_for(9, wanted=9), 9 * score_for(1, wanted=1))


class AfterEatingTest(unittest.TestCase):
    def test_taking_the_wanted_digit_moves_the_cycle_on(self):
        self.assertEqual(after_eating(4, wanted=4), 5)

    def test_taking_the_wanted_nine_wraps(self):
        self.assertEqual(after_eating(9, wanted=9), 1)

    def test_a_wrong_bite_leaves_the_target_exactly_where_it_was(self):
        # There is no buying your way forward: a wrong digit is a fine,
        # not a move through the cycle.
        self.assertEqual(after_eating(6, wanted=2), 2)
        self.assertEqual(after_eating(1, wanted=2), 2)


class EdibleTest(unittest.TestCase):
    def test_finds_only_the_wanted_digit(self):
        board = Board.parse("|1 2 3|\n|  A  |")

        self.assertEqual(edible(board, 2), [(0, 2)])

    def test_reports_nothing_when_the_wanted_digit_is_absent(self):
        # The common case: five of the nine digits are out, so the one we
        # need is missing better than a third of the time.
        board = Board.parse("|1 2 3|\n|  A  |")

        self.assertEqual(edible(board, 7), [])

    def test_finds_every_cell_holding_the_wanted_digit(self):
        board = Board.parse("|3 3 1|\n|  A  |")

        self.assertEqual(sorted(edible(board, 3)), [(0, 0), (0, 2)])


class DeclaredWantedTest(unittest.TestCase):
    def test_reads_the_digit_when_the_payload_states_one(self):
        self.assertEqual(declared_wanted({"next_digit": 6}), 6)

    def test_reads_it_from_a_string_too(self):
        self.assertEqual(declared_wanted({"expected_digit": "4"}), 4)

    def test_absent_when_the_payload_says_nothing(self):
        self.assertIsNone(declared_wanted({"board": "|A|"}))

    def test_rubbish_is_ignored_rather_than_believed(self):
        for value in (0, 10, -1, "", "seven", None, True, 3.5):
            self.assertIsNone(declared_wanted({"next_digit": value}), value)


class TurnStateWantedTest(unittest.TestCase):
    def test_a_stated_digit_is_carried_and_flagged_as_stated(self):
        state = _state("|A 5|", next_digit=5)

        self.assertEqual(state.wanted, 5)
        self.assertTrue(state.wanted_declared)

    def test_without_one_the_cycle_is_assumed_to_start_at_the_bottom(self):
        state = _state("|A 5|")

        self.assertEqual(state.wanted, FIRST_WANTED)
        self.assertFalse(state.wanted_declared)


class SequenceTrackerTest(unittest.TestCase):
    """Both cycles are read off the score jumps rather than the board: the
    piece eaten is replaced the same turn, and the replacement can land on
    the cell just cleared."""

    def test_both_snakes_start_on_the_first_digit(self):
        progress = SequenceTracker().follow(_state("|A  2 B|"))

        self.assertEqual((progress.mine, progress.theirs), (FIRST_WANTED, FIRST_WANTED))

    def test_a_stated_digit_is_taken_over_anything_inferred(self):
        progress = SequenceTracker().follow(_state("|A  2 B|", next_digit=8))

        self.assertEqual(progress.mine, 8)

    def test_our_correct_bite_advances_our_cycle_alone(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A1   B|"))

        # We took the 1: +100 to us, an ordinary +1 to them.
        progress = tracker.follow(_state("|aA   B|", score_1=100, score_2=1))

        self.assertEqual(progress.mine, 2)
        self.assertEqual(progress.theirs, 1)

    def test_their_correct_bite_advances_theirs_alone(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A   1B|"))

        progress = tracker.follow(_state("|A   Bb|", score_1=1, score_2=100))

        self.assertEqual(progress.mine, 1)
        self.assertEqual(progress.theirs, 2)

    def test_a_wrong_bite_costs_us_but_does_not_move_the_cycle(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A7   B|"))

        # -500 says we bit something we didn't want; the target stands.
        progress = tracker.follow(_state("|aA   B|", score_1=-500, score_2=1))

        self.assertEqual(progress.mine, FIRST_WANTED)

    def test_what_a_wrong_bite_swallowed_never_has_to_be_identified(self):
        # No board is consulted at all, which matters because a board can
        # lie here: the piece taken is replaced the same turn.
        tracker = SequenceTracker()
        tracker.follow(_state("|A    B|"))

        progress = tracker.follow(_state("|aA   B|", score_1=-500, score_2=1))

        self.assertEqual(progress.mine, FIRST_WANTED)

    def test_an_ordinary_move_leaves_both_cycles_alone(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A  1 B|"))

        progress = tracker.follow(_state("|aA 1 B|", score_1=1, score_2=1))

        self.assertEqual((progress.mine, progress.theirs), (1, 1))

    def test_both_cycles_can_move_on_the_same_pair_of_moves(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A1  1B|"))

        progress = tracker.follow(_state("|aA  Bb|", score_1=100, score_2=100))

        self.assertEqual((progress.mine, progress.theirs), (2, 2))

    def test_each_game_keeps_its_own_place(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A1   B|", game_id="one"))
        tracker.follow(_state("|A    B|", game_id="two"))

        first = tracker.follow(_state("|aA   B|", game_id="one", score_1=100, score_2=1))
        second = tracker.follow(_state("|aA   B|", game_id="two", score_1=1, score_2=1))

        self.assertEqual(first.mine, 2)
        self.assertEqual(second.mine, 1)

    def test_a_forgotten_game_starts_over_rather_than_leaking(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A1   B|"))
        tracker.forget("g")

        progress = tracker.follow(_state("|aA   B|", score_1=100, score_2=1))

        self.assertEqual(progress.mine, FIRST_WANTED)

    def test_reading_from_side_b_keeps_the_two_scores_the_right_way_round(self):
        tracker = SequenceTracker()
        tracker.follow(_state("|A   1B|", side="B"))

        # We are B, so score_2 is ours: we ate, they didn't.
        progress = tracker.follow(_state("|A   Bb|", side="B", score_1=1, score_2=100))

        self.assertEqual(progress.mine, 2)
        self.assertEqual(progress.theirs, 1)


if __name__ == "__main__":
    unittest.main()

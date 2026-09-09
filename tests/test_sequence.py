"""The numbered-food rule: which digit may be eaten, what it pays, and
how the bot knows where in the cycle a game is."""
import unittest
from unittest import mock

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


def _state(board: str, side: str = "A", game_id: str = "g", **extra) -> TurnState:
    data = {
        "game_id": game_id, "turn_token": "t", "board": board, "side": side,
        "score_1": 0, "score_2": 0, "remaining_moves": 300,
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

    def test_a_wrong_bite_carries_the_cycle_with_it_by_default(self):
        # Unconfirmed -- see WRONG_BITE_ADVANCES in game/sequence.py.
        self.assertEqual(after_eating(6, wanted=2), 7)

    def test_the_other_reading_leaves_the_target_where_it_was(self):
        with mock.patch("game.sequence.WRONG_BITE_ADVANCES", False):
            self.assertEqual(after_eating(6, wanted=2), 2)
            self.assertEqual(after_eating(2, wanted=2), 3)  # a right bite still advances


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
    def test_the_first_turn_of_a_game_wants_the_first_digit(self):
        self.assertEqual(SequenceTracker().wanted_for(_state("|A  2 |")), FIRST_WANTED)

    def test_a_stated_digit_is_taken_over_anything_inferred(self):
        tracker = SequenceTracker()

        self.assertEqual(tracker.wanted_for(_state("|A  2 |", next_digit=8)), 8)

    def test_eating_the_wanted_digit_advances_the_cycle(self):
        tracker = SequenceTracker()
        tracker.wanted_for(_state("|A1   |"))          # the 1 is one step right

        # ...we take it, so next turn our head is standing where it was.
        self.assertEqual(tracker.wanted_for(_state("|aA   |")), 2)

    def test_a_move_that_eats_nothing_leaves_the_cycle_alone(self):
        tracker = SequenceTracker()
        tracker.wanted_for(_state("|A  1 |"))

        self.assertEqual(tracker.wanted_for(_state("|aA 1 |")), 1)

    def test_each_game_keeps_its_own_place_in_the_cycle(self):
        tracker = SequenceTracker()
        tracker.wanted_for(_state("|A1   |", game_id="one"))
        tracker.wanted_for(_state("|A    |", game_id="two"))

        self.assertEqual(tracker.wanted_for(_state("|aA   |", game_id="one")), 2)
        self.assertEqual(tracker.wanted_for(_state("|aA   |", game_id="two")), 1)

    def test_a_forgotten_game_starts_over_rather_than_leaking(self):
        tracker = SequenceTracker()
        tracker.wanted_for(_state("|A1   |"))
        tracker.forget("g")

        self.assertEqual(tracker.wanted_for(_state("|aA   |")), FIRST_WANTED)

    def test_a_board_with_no_snake_of_ours_holds_the_cycle_still(self):
        tracker = SequenceTracker()
        tracker.wanted_for(_state("|A1   |"))

        self.assertEqual(tracker.wanted_for(_state("|     |")), FIRST_WANTED)


if __name__ == "__main__":
    unittest.main()

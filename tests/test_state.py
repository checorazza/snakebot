import unittest

from game.board import Board

from game.state import TurnState


class TurnStateTest(unittest.TestCase):
    def test_from_event_data(self):
        data = {
            "board": "...\n...",
            "side": "N",
            "score_1": 1,
            "score_2": 2,
            "game_id": "g_1",
            "turn_token": "t_1",
        }
        state = TurnState.from_event_data(data)

        self.assertEqual(state.game_id, "g_1")
        self.assertEqual(state.turn_token, "t_1")
        self.assertEqual(state.side, "N")
        self.assertEqual(state.score_1, 1)
        self.assertEqual(state.score_2, 2)
        self.assertEqual(state.board.height, 2)


class MovesLeftTest(unittest.TestCase):
    def _state(self, remaining: int) -> TurnState:
        return TurnState(
            game_id="g", turn_token="t", board=Board.parse("|A  |"), side="A",
            score_1=0, score_2=0, remaining_moves=remaining,
        )

    def test_both_sides_moves_are_counted_and_ours_is_next(self):
        self.assertEqual(self._state(300).moves_left, 150)
        self.assertEqual(self._state(299).moves_left, 150)
        self.assertEqual(self._state(2).moves_left, 1)
        self.assertEqual(self._state(1).moves_left, 1)

    def test_an_unstated_count_means_no_horizon(self):
        self.assertIsNone(self._state(0).moves_left)


class MultiplierTest(unittest.TestCase):
    """The multipliers are the one part of the position the board doesn't
    show, so they come from the payload."""

    def _state(self, side: str, **extra) -> TurnState:
        data = {
            "game_id": "g", "turn_token": "t", "board": "|A  B|", "side": side,
            "score_1": 0, "score_2": 0, "remaining_moves": 300, **extra,
        }
        return TurnState.from_event_data(data)

    def test_each_side_reads_its_own(self):
        first = self._state("A", multiplier_1=4, multiplier_2=2)
        second = self._state("B", multiplier_1=4, multiplier_2=2)

        self.assertEqual((first.multiplier, first.their_multiplier), (4, 2))
        self.assertEqual((second.multiplier, second.their_multiplier), (2, 4))

    def test_a_payload_from_before_the_rule_reads_as_one(self):
        state = self._state("A")

        self.assertEqual((state.multiplier, state.their_multiplier), (1, 1))

    def test_nonsense_reads_as_one_rather_than_taking_the_bot_down(self):
        state = self._state("A", multiplier_1=None, multiplier_2=0)

        self.assertEqual((state.multiplier, state.their_multiplier), (1, 1))


if __name__ == "__main__":
    unittest.main()

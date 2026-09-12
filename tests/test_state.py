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


if __name__ == "__main__":
    unittest.main()

import unittest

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


if __name__ == "__main__":
    unittest.main()

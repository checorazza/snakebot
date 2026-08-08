import unittest

from gui.status import format_status


class FormatStatusTest(unittest.TestCase):
    def test_your_turn_shows_scores_and_remaining_moves(self):
        data = {
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "remaining_moves": 295,
        }
        status = format_status("your_turn", data)
        self.assertIn("Vibora: 3", status)
        self.assertIn("mibotdos: 2", status)
        self.assertIn("295", status)

    def test_game_over_shows_winner(self):
        data = {
            "player_1": "Vibora",
            "score_1": 1003,
            "player_2": "mibotdos",
            "score_2": -498,
            "winner": "Vibora",
        }
        status = format_status("game_over", data)
        self.assertIn("GAME OVER", status)
        self.assertIn("winner: Vibora", status)


if __name__ == "__main__":
    unittest.main()

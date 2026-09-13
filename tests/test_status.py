import unittest

from gui.status import format_game_progress, format_game_result, format_status

OURS = frozenset({"mibotdos", "mibot"})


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


class FormatGameResultTest(unittest.TestCase):
    """The terminal's one line per game -- see `main._status_reporter`."""

    def test_our_side_goes_first_even_when_the_server_dealt_us_second(self):
        data = {
            "player_1": "Vibora",
            "score_1": 1003,
            "player_2": "mibotdos",
            "score_2": -498,
            "winner": "Vibora",
        }
        self.assertEqual(
            format_game_result(data, OURS),
            "LOSS     mibotdos: -498   Vibora: 1003",
        )

    def test_a_win_as_the_first_seat_keeps_the_order(self):
        data = {
            "player_1": "mibot",
            "score_1": 3443,
            "player_2": "rivaluno",
            "score_2": 2843,
            "winner": "mibot",
        }
        self.assertEqual(
            format_game_result(data, OURS),
            "WIN      mibot: 3443   rivaluno: 2843",
        )

    def test_a_draw_is_reported_by_the_server_as_a_winner_named_tie(self):
        data = {
            "player_1": "mibot",
            "score_1": 150,
            "player_2": "rivaluno",
            "score_2": 150,
            "winner": "tie",
        }
        self.assertEqual(
            format_game_result(data, OURS),
            "TIE      mibot: 150   rivaluno: 150",
        )

    def test_a_game_with_no_winner_never_finished(self):
        data = {
            "player_1": "rivaluno",
            "score_1": 7,
            "player_2": "mibot",
            "score_2": 6,
            "winner": None,
        }
        self.assertEqual(
            format_game_result(data, OURS),
            "ABORTED  mibot: 6   rivaluno: 7",
        )

    def test_a_game_between_two_of_our_own_accounts_keeps_the_servers_order(self):
        data = {
            "player_1": "mibot",
            "score_1": 10,
            "player_2": "mibotdos",
            "score_2": 20,
            "winner": "mibotdos",
        }
        self.assertEqual(
            format_game_result(data, OURS),
            "WIN      mibot: 10   mibotdos: 20",
        )

    def test_missing_fields_fall_back_instead_of_raising(self):
        self.assertEqual(format_game_result({}), "ABORTED  ?: 0   ?: 0")


class FormatGameProgressTest(unittest.TestCase):
    """The same line while the game is still running -- see `main._status_reporter`."""

    def test_our_side_goes_first_with_the_outcome_column_left_blank(self):
        data = {
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "remaining_moves": 295,
        }
        self.assertEqual(
            format_game_progress(data, OURS),
            "         mibotdos: 2   Vibora: 3   (moves left: 295)",
        )

    def test_missing_fields_fall_back_instead_of_raising(self):
        self.assertEqual(format_game_progress({}), "         ?: 0   ?: 0   (moves left: ?)")


if __name__ == "__main__":
    unittest.main()

import unittest

from game.analysis import analyze
from game.board import Board
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _state(board: Board, side: str = "A") -> TurnState:
    return TurnState(game_id="g_1", turn_token="t_1", board=board, side=side, score_1=0, score_2=0)


class AnalyzeTest(unittest.TestCase):
    def test_no_own_snake_returns_a_safe_neutral_default(self):
        state = _state(Board.parse(_row("")))

        analysis = analyze(state)

        self.assertFalse(analysis.immediate_danger)
        self.assertFalse(analysis.i_am_trappable)
        self.assertFalse(analysis.opponent_trappable)
        self.assertEqual(analysis.attack_opportunity_score, 0.0)
        self.assertFalse(analysis.can_reach_food)
        self.assertEqual(analysis.food_opportunity_score, 0.0)
        self.assertEqual(analysis.my_reachable_space, 0)
        self.assertFalse(analysis.board_crowded)

    def test_open_board_has_no_danger_and_plenty_of_space(self):
        rows = [_row("") for _ in range(10)]
        rows[5] = _row("     A         ")
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertFalse(analysis.immediate_danger)
        self.assertFalse(analysis.i_am_trappable)
        self.assertFalse(analysis.board_crowded)
        self.assertEqual(analysis.my_reachable_space, 150)  # every cell, including our own head

    def test_boxed_into_a_corner_is_immediate_danger_and_trappable(self):
        # Head at (0,0) with only a single cell of room to retreat into.
        rows = [_row("Aa", width=3), _row("a", width=3)]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.immediate_danger)
        self.assertTrue(analysis.i_am_trappable)
        self.assertTrue(analysis.board_crowded)
        self.assertEqual(analysis.my_reachable_space, 1)

    def test_opponent_sealed_into_a_small_pocket_is_trappable(self):
        rows = [
            _row("Bba"),
            _row("  a"),
            _row("aaa"),
            _row(""),
            _row("     A"),
        ]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.opponent_trappable)
        self.assertEqual(analysis.opponent_reachable_space, 3)
        self.assertFalse(analysis.i_am_trappable)
        self.assertFalse(analysis.immediate_danger)

    def test_attack_opportunity_score_rewards_cutting_off_a_corridor(self):
        # A single-cell corridor at (2,4) connects the opponent's room to
        # the rest of the board; stepping onto it (from the room-1 side,
        # not yet standing in the doorway) measurably shrinks how much of
        # the board the opponent could still reach.
        def _row_with(markers: dict[int, str], width: int = 9) -> str:
            chars = [" "] * width
            for col, ch in markers.items():
                chars[col] = ch
            return "|" + "".join(chars) + "|"

        rows = [
            _row_with({c: "a" for c in range(9)}),
            _row_with({0: "a", 2: "B", 4: "a", 8: "a"}),
            _row_with({0: "a", 3: "A", 4: " ", 8: "a"}),
            _row_with({0: "a", 4: "a", 8: "a"}),
            _row_with({c: "a" for c in range(9)}),
        ]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertGreater(analysis.attack_opportunity_score, 0.0)
        self.assertLessEqual(analysis.attack_opportunity_score, 1.0)

    def test_food_reachable_and_winnable_scores_positively(self):
        rows = [_row("") for _ in range(5)]
        rows[2] = _row("  A  *        ")
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.can_reach_food)
        self.assertTrue(analysis.food_race_winnable)  # no opponent: trivially winnable
        self.assertGreater(analysis.food_opportunity_score, 0.0)

    def test_food_sealed_behind_a_wall_is_unreachable(self):
        rows = ["  aaa  ", "  a*a  ", "  aaa  ", "       ", "   A   "]
        state = _state(Board.parse("\n".join("|" + r.ljust(7) + "|" for r in rows)))

        analysis = analyze(state)

        self.assertFalse(analysis.can_reach_food)
        self.assertFalse(analysis.food_race_winnable)
        self.assertEqual(analysis.food_opportunity_score, 0.0)

    def test_food_race_lost_to_a_closer_opponent(self):
        rows = [_row("B"), _row(""), _row(""), _row("    *"), _row("          A")]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.can_reach_food)
        self.assertFalse(analysis.food_race_winnable)

    def test_no_legal_move_is_reported_as_immediate_danger_and_trappable(self):
        # Fully boxed in on all four sides.
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.immediate_danger)
        self.assertTrue(analysis.i_am_trappable)
        self.assertEqual(analysis.my_reachable_space, 1)  # just the cell we're already on


if __name__ == "__main__":
    unittest.main()


class FoodRaceTest(unittest.TestCase):
    """`food_race_winnable` asks whether *any* reachable food is winnable,
    not whether the nearest one is. Scoring only the nearest piece made
    `bot.tactics.StrategySelector` give up on food entirely whenever the
    opponent happened to be closer to one of the three -- 34% of all
    turns played across the logged full-length losses."""

    def test_winnable_when_a_further_piece_is_ours_even_if_the_nearest_is_not(self):
        rows = [
            _row("A  *B"),   # the opponent is one step from the food at (0, 3)
            _row(""),
            _row("*"),       # ...but this one is three steps away for us, and six for them
        ]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.can_reach_food)
        self.assertTrue(analysis.food_race_winnable)

    def test_not_winnable_when_the_opponent_beats_us_to_every_piece(self):
        rows = [
            _row("A"),
            _row(""),
            _row("   *B"),
        ]
        state = _state(Board.parse("\n".join(rows)))

        analysis = analyze(state)

        self.assertTrue(analysis.can_reach_food)
        self.assertFalse(analysis.food_race_winnable)

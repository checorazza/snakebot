import unittest

from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _state(board: Board, side: str = "A") -> TurnState:
    return TurnState(game_id="g_1", turn_token="t_1", board=board, side=side, score_1=0, score_2=0)


class ForTurnTest(unittest.TestCase):
    def test_returns_none_when_there_is_no_own_snake_on_the_board(self):
        state = _state(Board.parse(_row("")))
        self.assertIsNone(SafetyContext.for_turn(state))

    def test_blocked_is_just_our_own_body_when_there_is_no_opponent(self):
        state = _state(Board.parse(_row("  A")))
        context = SafetyContext.for_turn(state)

        self.assertIsNotNone(context)
        self.assertIsNone(context.opponent)
        self.assertEqual(context.blocked, frozenset({(0, 2)}))

    def test_blocked_is_the_union_of_both_snakes_bodies(self):
        rows = ["aB ", "a  ", "A b"]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))
        context = SafetyContext.for_turn(state)

        self.assertIsNotNone(context)
        self.assertIsNotNone(context.opponent)
        self.assertEqual(
            context.blocked,
            frozenset({(0, 0), (0, 1), (1, 0), (2, 0), (2, 2)}),
        )


class SafeMovesTest(unittest.TestCase):
    def test_excludes_out_of_bounds_directions(self):
        state = _state(Board.parse("|A|"))  # 1x1 board -- every direction leaves it
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.safe_moves, [])

    def test_excludes_directions_that_step_into_blocked_cells(self):
        rows = [" a ", "aAa", " a "]  # boxed in on all four sides by our own body
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.safe_moves, [])

    def test_open_directions_are_all_returned(self):
        state = _state(Board.parse(_row("  A")))
        context = SafetyContext.for_turn(state)

        self.assertCountEqual(context.safe_moves, [Direction.LEFT, Direction.RIGHT])


if __name__ == "__main__":
    unittest.main()

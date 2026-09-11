import unittest
from dataclasses import replace

from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _state(board: Board, side: str = "A") -> TurnState:
    return TurnState(game_id="g_1", turn_token="t_1", board=board, side=side, score_1=0, score_2=0)


def _with_wanted(context: SafetyContext, wanted: int) -> SafetyContext:
    """The edible digit is read off the board, so a test that wants a
    particular one says so directly rather than doctoring the board."""
    return replace(context, wanted=wanted)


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


class WrongDigitTest(unittest.TestCase):
    """Only one digit may be eaten; the rest cost 500, so they are struck
    off the candidate list -- but never at the price of a legal move."""

    def _context(self, rows, wanted=1):
        board = Board.parse("\n".join(rows))
        return _with_wanted(SafetyContext.for_turn(_state(board)), wanted)

    def test_a_move_onto_a_digit_we_do_not_want_is_dropped(self):
        # RIGHT eats a 4 while we want the 1; LEFT and DOWN are clean.
        context = self._context(["| A4|", "|   |"], wanted=1)

        self.assertNotIn(Direction.RIGHT, context.safe_moves)
        self.assertIn(Direction.RIGHT, context.survivable_moves)

    def test_the_digit_we_do_want_is_left_alone(self):
        context = self._context(["| A4|", "|   |"], wanted=4)

        self.assertIn(Direction.RIGHT, context.safe_moves)

    def test_a_wrong_digit_is_taken_rather_than_dying(self):
        # Walled in on three sides with only a 7 to step on: it costs 500,
        # which still beats the 1500 a death costs.
        context = self._context(["|aA7|", "|aaa|"], wanted=2)

        self.assertEqual(context.safe_moves, [Direction.RIGHT])

    def test_an_empty_neighbourhood_is_unaffected(self):
        context = self._context(["| A |", "|   |"], wanted=1)

        self.assertEqual(sorted(context.safe_moves), sorted(context.survivable_moves))


class ContestedCellsTest(unittest.TestCase):
    def test_is_empty_without_an_opponent(self):
        state = _state(Board.parse(_row("  A")))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.contested, frozenset())

    def test_is_the_free_cells_touching_the_opponents_head(self):
        rows = ["   ", " B ", "  A"]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.contested, frozenset({(0, 1), (2, 1), (1, 0), (1, 2)}))

    def test_excludes_cells_that_are_already_blocked(self):
        rows = ["   ", "aB ", " A "]  # (1, 0) is our body, (2, 1) is our head
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.contested, frozenset({(0, 1), (1, 2)}))

    def test_excludes_cells_off_the_board(self):
        rows = ["B ", "A "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.contested, frozenset({(0, 1)}))


class SpaceAfterTest(unittest.TestCase):
    def test_counts_every_cell_reachable_from_where_the_move_lands(self):
        state = _state(Board.parse("\n".join([_row("A", 4), _row("", 4)])))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.space_after(Direction.RIGHT, contested=False), 7)

    def test_treats_the_opponents_next_move_cells_as_walls(self):
        # The opponent's head at (0, 2) can step into (0, 1) or (1, 2),
        # so neither counts as room we can rely on having.
        rows = ["|A B|", "|   |", "|   |"]
        state = _state(Board.parse("\n".join(rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.space_after(Direction.DOWN, contested=False), 7)
        self.assertEqual(context.space_after(Direction.DOWN), 5)


class UncontestedMovesTest(unittest.TestCase):
    def test_keeps_moves_that_still_fit_our_body_after_the_opponents_reply(self):
        state = _state(Board.parse("\n".join([_row("A"), _row(""), _row("")])))
        context = SafetyContext.for_turn(state)

        self.assertEqual(set(context.uncontested_moves), {Direction.RIGHT, Direction.DOWN})

    def test_is_empty_when_every_safe_move_leads_somewhere_too_small(self):
        rows = ["|aaA|", "|aa |"]  # a 5-cell snake with a single free cell below its head
        state = _state(Board.parse("\n".join(rows)))
        context = SafetyContext.for_turn(state)

        self.assertEqual(context.safe_moves, [Direction.DOWN])
        self.assertEqual(context.uncontested_moves, [])


if __name__ == "__main__":
    unittest.main()

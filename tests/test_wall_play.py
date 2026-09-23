"""How the bot plays the `#`: avoided like a wrong digit, taken over a
death, never walked through, and charged to whoever butts it.

The wall is the only cell on the board that is impassable without being
fatal, so it sits across the seam between `blocked` (cells nobody can
stand on) and death (what ends the match). These are the tests that hold
that seam in place.
"""
import unittest

from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import Position, Search
from game.state import TurnState
from game.walls import WALL_PENALTY


def _context(rows: list[str], side: str = "A", **extra) -> SafetyContext:
    state = TurnState(
        game_id="g", turn_token="t", board=Board.parse("\n".join(rows)),
        side=side, score_1=0, score_2=0, remaining_moves=200, **extra,
    )
    return SafetyContext.for_turn(state)


def _row(content: str, width: int = 12) -> str:
    return "|" + content.ljust(width) + "|"


class BlockedButNotDeadlyTest(unittest.TestCase):
    ROWS = [_row(" #          "),
            _row(" A     1   B"),
            _row("            ")]

    def test_the_wall_is_read_off_the_board(self):
        self.assertEqual(_context(self.ROWS).walls, frozenset({(0, 1)}))

    def test_a_wall_cell_counts_as_blocked(self):
        # Nothing can stand on it, so every reachability question treats
        # it as solid -- that is what `blocked` means.
        self.assertIn((0, 1), _context(self.ROWS).blocked)

    def test_walking_at_it_is_survivable(self):
        self.assertIn(Direction.UP, _context(self.ROWS).survivable_moves)

    def test_but_it_is_not_a_move_we_would_choose(self):
        self.assertNotIn(Direction.UP, _context(self.ROWS).safe_moves)

    def test_space_after_butting_it_is_the_room_we_already_have(self):
        # We do not move, so the room left is measured from where we
        # stand, not from inside the `#`.
        context = _context(self.ROWS)

        self.assertEqual(
            context.space_after(Direction.UP, contested=False),
            context.board.reachable_area(context.me.head, context.blocked),
        )


class LastResortTest(unittest.TestCase):
    """Cornered, 500 points beats 1500 and the rest of the match."""

    # A is in a pocket: its own body behind it, the edges either side, and
    # a `#` the only cell that is not a body or an edge.
    ROWS = ["|aaaa|",
            "|aA #|",
            "|aaaa|"]

    def test_the_wall_is_the_only_move_left(self):
        context = _context(self.ROWS)

        self.assertEqual(context.survivable_moves, [Direction.RIGHT])

    def test_and_safe_moves_offers_it_rather_than_nothing(self):
        # `safe_moves` filters out fines only while that leaves something
        # to play; here it must not filter the wall away.
        self.assertEqual(_context(self.ROWS).safe_moves, [Direction.RIGHT])

    def test_the_search_plays_it(self):
        self.assertEqual(Search().best_move(_context(self.ROWS)), Direction.RIGHT)


class ScoringTest(unittest.TestCase):
    ROWS = [_row(" #          "),
            _row(" A     1   B"),
            _row("            ")]

    def test_butting_it_costs_five_hundred_and_does_not_move_us(self):
        position = Position.from_context(_context(self.ROWS), 1)

        gained, after = Search()._advanced(position, Direction.UP)

        self.assertEqual(gained, float(WALL_PENALTY))
        self.assertEqual(after.mine.cells, position.mine.cells)

    def test_the_wall_shrinks_whether_or_not_we_hit_it(self):
        position = Position.from_context(_context(self.ROWS), 1)

        _, after = Search()._advanced(position, Direction.UP)

        # A length-1 wall is gone the round after.
        self.assertEqual(after.walls, frozenset())

    def test_an_ordinary_move_is_unaffected(self):
        position = Position.from_context(_context(self.ROWS), 1)

        gained, after = Search()._advanced(position, Direction.DOWN)

        self.assertEqual(gained, 0.0)
        self.assertNotEqual(after.mine.cells, position.mine.cells)


class TheirWallTest(unittest.TestCase):
    """Their 500 is our gain, exactly as their bite is our loss."""

    # B has the wall directly above it and open board below.
    ROWS = [_row("          # "),
            _row(" A        B "),
            _row("            ")]

    def test_a_reply_into_the_wall_is_not_counted_as_killing_them(self):
        position = Position.from_context(_context(self.ROWS), 1)

        self.assertIsNotNone(Search()._after_reply(position, Direction.UP))

    def test_they_are_not_expected_to_butt_it_while_they_have_a_choice(self):
        from game.search import _their_replies

        position = Position.from_context(_context(self.ROWS), 1)

        self.assertNotIn(Direction.UP, _their_replies(position))

    def test_their_bump_is_worth_more_to_us_than_an_ordinary_reply(self):
        position = Position.from_context(_context(self.ROWS), 1)
        search = Search()

        bumped = search._after_reply(position, Direction.UP)
        ordinary = search._after_reply(position, Direction.DOWN)

        self.assertGreater(bumped, ordinary)


if __name__ == "__main__":
    unittest.main()

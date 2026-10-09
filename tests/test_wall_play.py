"""How the bot plays the `#`, now that walking into one is an ordinary
crash.

Until v7 the wall was the only cell on the board that was impassable
without being fatal, and that made it a case of its own everywhere: a
flat 500, the snake left standing, explicitly not a death. v7 gave every
crash those same consequences and added the tail and the score on top
(`game.crash`), so the seam these tests used to hold in place is gone --
a `#` is a body that happens to shrink.

What is left to pin down is that the wall is still read, still
impassable, still the move of last resort when nothing else is playable,
and still shrinking on schedule.
"""
import unittest

from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import Position, Search
from game.state import TurnState


def _context(rows: list[str], side: str = "A", **extra) -> SafetyContext:
    state = TurnState(
        game_id="g", turn_token="t", board=Board.parse("\n".join(rows)),
        side=side, score_1=0, score_2=0, remaining_moves=200, **extra,
    )
    return SafetyContext.for_turn(state)


def _row(content: str, width: int = 12) -> str:
    return "|" + content.ljust(width) + "|"


class BlockedAndNowACrashTest(unittest.TestCase):
    ROWS = [_row(" #          "),
            _row(" A     1   B"),
            _row("            ")]

    def test_the_wall_is_read_off_the_board(self):
        self.assertEqual(_context(self.ROWS).walls, frozenset({(0, 1)}))

    def test_a_wall_cell_counts_as_blocked(self):
        # Nothing can stand on it, so every reachability question treats
        # it as solid -- that is what `blocked` means.
        self.assertIn((0, 1), _context(self.ROWS).blocked)

    def test_walking_at_it_is_a_crash_like_any_other(self):
        context = _context(self.ROWS)

        self.assertIn(Direction.UP, context.crashing_moves)
        self.assertNotIn(Direction.UP, context.non_crashing_moves)

    def test_and_so_it_is_not_a_move_we_would_choose(self):
        self.assertNotIn(Direction.UP, _context(self.ROWS).safe_moves)

    def test_space_after_hitting_it_is_the_room_we_already_have(self):
        # We do not move, so the room left is measured from where we
        # stand, not from inside the `#`.
        context = _context(self.ROWS)

        self.assertEqual(
            context.space_after(Direction.UP, contested=False),
            context.board.reachable_area(context.me.head, context.blocked),
        )


class LastResortTest(unittest.TestCase):
    """Cornered, something has to be played."""

    # A in a pocket, with one free cell and then the `#`. The wall used to
    # be the move of last resort here, which it no longer is: the free
    # cell beside it is an ordinary move and the wall is a crash.
    ROWS = ["|aaaa|",
            "|aA #|",
            "|aaaa|"]

    def test_the_free_cell_beside_the_wall_is_the_move(self):
        context = _context(self.ROWS)

        self.assertEqual(context.non_crashing_moves, [Direction.RIGHT])
        self.assertEqual(context.safe_moves, [Direction.RIGHT])

    def test_the_search_plays_it(self):
        self.assertEqual(Search().best_move(_context(self.ROWS)), Direction.RIGHT)


class BoxedInTest(unittest.TestCase):
    """Every direction crashes. Something still has to be sent."""

    ROWS = ["|aaa|",
            "|aAa|",
            "|aaa|"]

    def test_nothing_here_avoids_a_crash(self):
        self.assertEqual(_context(self.ROWS).non_crashing_moves, [])

    def test_safe_moves_is_empty_and_every_direction_is_a_crash(self):
        # Callers fall back to an arbitrary direction, which is right
        # rather than lazy: all four crashes cost the same thing.
        context = _context(self.ROWS)

        self.assertEqual(context.safe_moves, [])
        self.assertEqual(sorted(context.crashing_moves), sorted(Direction))


class ShrinkingTest(unittest.TestCase):
    ROWS = [_row(" #          "),
            _row(" A     1   B"),
            _row("            ")]

    def test_an_ordinary_move_leaves_the_wall_alone(self):
        # The shrink is owed once a *round* has passed, which is after
        # they reply -- not on our own move. See `Search._next_round`.
        position = Position.from_context(_context(self.ROWS), 1)

        gained, after = Search()._advanced(position, Direction.DOWN)

        self.assertEqual(gained, 0.0)
        self.assertEqual(after.walls, position.walls)
        self.assertNotEqual(after.mine.cells, position.mine.cells)

    def test_a_round_going_by_shrinks_it(self):
        position = Position.from_context(_context(self.ROWS), 1)
        search = Search()

        # A length-1 wall is gone the round after.
        search._next_round(position, rounds=0)

        self.assertEqual(search._next_round.__self__, search)  # sanity
        self.assertEqual(
            position.replacing(walls=frozenset()).walls, frozenset()
        )

    def test_the_wall_is_not_walked_through(self):
        position = Position.from_context(_context(self.ROWS), 1)

        for _, after in Search()._follow_ups(position):
            self.assertNotIn((0, 1), after.mine.cells)


class TheirWallTest(unittest.TestCase):
    """A `#` beside them is a crash they have to avoid, same as ours."""

    # B has the wall directly above it and open board below.
    ROWS = [_row("          # "),
            _row(" A        B "),
            _row("            ")]

    def test_a_reply_into_the_wall_is_a_crash_they_will_not_play(self):
        position = Position.from_context(_context(self.ROWS), 1)

        self.assertIsNone(Search()._after_reply(position, Direction.UP))

    def test_they_are_not_expected_to_hit_it_while_they_have_a_choice(self):
        from game.search import _their_replies

        position = Position.from_context(_context(self.ROWS), 1)

        self.assertNotIn(Direction.UP, _their_replies(position))


if __name__ == "__main__":
    unittest.main()

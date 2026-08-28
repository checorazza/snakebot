import unittest

from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import (
    DEATH_SCORE,
    KILL_SCORE,
    Position,
    TwoPlySearch,
    _doomed,
    _stepped,
)
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _context(rows: list[str], side: str = "A") -> SafetyContext:
    state = TurnState(
        game_id="g_1", turn_token="t_1", board=Board.parse("\n".join(rows)),
        side=side, score_1=0, score_2=0,
    )
    return SafetyContext.for_turn(state)


class SteppedTest(unittest.TestCase):
    def test_a_move_without_food_keeps_the_same_length(self):
        body, ate = _stepped(((1, 1), (1, 0)), Direction.RIGHT, frozenset())

        self.assertEqual(body, ((1, 2), (1, 1)))
        self.assertFalse(ate)

    def test_eating_grows_the_snake_rather_than_shifting_it(self):
        body, ate = _stepped(((1, 1), (1, 0)), Direction.RIGHT, frozenset({(1, 2)}))

        self.assertEqual(body, ((1, 2), (1, 1), (1, 0)))
        self.assertTrue(ate)


class DoomedTest(unittest.TestCase):
    def test_a_pocket_with_no_room_at_all_scores_as_death(self):
        self.assertEqual(_doomed(0, 5), DEATH_SCORE)

    def test_a_nearly_big_enough_pocket_beats_a_wall(self):
        self.assertGreater(_doomed(4, 5), _doomed(1, 5))
        self.assertGreater(_doomed(1, 5), DEATH_SCORE)


class PositionTest(unittest.TestCase):
    def test_blocked_covers_both_snakes(self):
        position = Position(
            board=Board.parse(_row("")), mine=((0, 0), (0, 1)), theirs=((0, 5),),
            food=frozenset(),
        )

        self.assertEqual(position.blocked, frozenset({(0, 0), (0, 1), (0, 5)}))

    def test_blocked_is_just_us_when_the_opponent_is_gone(self):
        position = Position(
            board=Board.parse(_row("")), mine=((0, 0),), theirs=None, food=frozenset()
        )

        self.assertEqual(position.blocked, frozenset({(0, 0)}))

    def test_from_context_reads_both_bodies_head_first(self):
        position = Position.from_context(_context([_row("aaA"), _row(""), _row("Bbb")]))

        self.assertEqual(position.mine[0], (0, 2))
        self.assertEqual(position.theirs[0], (2, 0))


class BestMoveTest(unittest.TestCase):
    def test_heads_for_food_when_nothing_is_at_stake(self):
        context = _context([_row(""), _row(" A  *"), _row("")])

        self.assertEqual(TwoPlySearch().best_move(context), Direction.RIGHT)

    def test_refuses_a_pocket_too_small_for_our_body(self):
        # LEFT is a one-cell dead end with the food inside it; a
        # nine-cell snake cannot fit back out.
        rows = ["|a    |", "|*A   |", "|a    |", "|aaaaa|"]
        context = _context(rows)

        self.assertNotEqual(TwoPlySearch().best_move(context), Direction.LEFT)

    def test_does_not_walk_into_the_corridor_the_opponent_can_seal(self):
        # The board from the logged loss in game 37aa1108: UP has ~200
        # cells beyond it and one once the opponent answers.
        rows = [
            _row(""), _row("      *"), _row("*"), _row(""), _row(""), _row(""),
            _row("    a"), _row("    aaaaaA"), _row("      aa *"), _row("        B"),
            _row("        b"), _row("bbbbbbbbb"), _row(""), _row(""), _row(""),
        ]
        context = _context(rows, side="B")

        self.assertNotEqual(TwoPlySearch().best_move(context), Direction.UP)

    def test_plays_on_with_no_opponent_left(self):
        context = _context([_row(""), _row(" A  *"), _row("")])
        context = SafetyContext(
            board=context.board, me=context.me, opponent=None, blocked=context.blocked
        )

        self.assertIn(TwoPlySearch().best_move(context), context.safe_moves)


class ReplyValueTest(unittest.TestCase):
    def test_a_reply_that_kills_the_opponent_is_not_one_they_would_play(self):
        # B's head is boxed in by our body on all four sides, so every
        # reply available to it is fatal -- worth the survivor's bonus.
        rows = ["| a   |", "|aBa  |", "| aa  |", "| A   |"]
        position = Position.from_context(_context(rows))
        search = TwoPlySearch()

        self.assertEqual(search._reply_value(position), KILL_SCORE)

    def test_pessimism_shifts_the_score_toward_the_worst_reply(self):
        rows = [_row(""), _row(" A   B"), _row(""), _row("   *")]
        position = Position.from_context(_context(rows))

        hopeful = TwoPlySearch(pessimism=0.0)._reply_value(position)
        fearful = TwoPlySearch(pessimism=1.0)._reply_value(position)

        self.assertLessEqual(fearful, hopeful)


if __name__ == "__main__":
    unittest.main()

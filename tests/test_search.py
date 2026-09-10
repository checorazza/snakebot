import unittest

from game.bodies import Body
from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import (
    DEATH_SCORE,
    KILL_SCORE,
    Position,
    ThreePlySearch,
    _doomed,
    _food_value,
    _stepped,
)
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _value_of(position: Position, decay: float = 0.8) -> float:
    reach = position.board.distances_from(position.mine.head, position.blocked)
    return _food_value(position, reach, decay)


def _context(rows: list[str], side: str = "A") -> SafetyContext:
    state = TurnState(
        game_id="g_1", turn_token="t_1", board=Board.parse("\n".join(rows)),
        side=side, score_1=0, score_2=0,
    )
    return SafetyContext.for_turn(state)


class SteppedTest(unittest.TestCase):
    def test_a_move_without_food_keeps_the_same_length(self):
        body, eaten = _stepped(Body(((1, 1), (1, 0)), True), Direction.RIGHT, {})

        self.assertEqual(body.cells, ((1, 2), (1, 1)))
        self.assertIsNone(eaten)

    def test_eating_grows_the_snake_rather_than_shifting_it(self):
        body, eaten = _stepped(Body(((1, 1), (1, 0)), True), Direction.RIGHT, {(1, 2): 7})

        self.assertEqual(body.cells, ((1, 2), (1, 1), (1, 0)))
        self.assertEqual(eaten, 7)

    def test_a_wrong_digit_is_swallowed_too_and_still_grows_us(self):
        # It costs 500 points, but it is gone from the board and we are
        # a cell longer for it -- see game/sequence.py.
        body, eaten = _stepped(Body(((1, 1), (1, 0)), True), Direction.RIGHT, {(1, 2): 4})

        self.assertEqual(body.cells, ((1, 2), (1, 1), (1, 0)))
        self.assertEqual(eaten, 4)

    def test_an_unordered_body_keeps_every_cell_rather_than_guess_a_tail(self):
        body, eaten = _stepped(Body(((1, 1), (1, 0)), False), Direction.RIGHT, {})

        self.assertEqual(body.cells, ((1, 2), (1, 1), (1, 0)))
        self.assertFalse(body.ordered)


class DoomedTest(unittest.TestCase):
    def test_a_pocket_with_no_room_at_all_scores_as_death(self):
        self.assertEqual(_doomed(0, 5), DEATH_SCORE)

    def test_a_nearly_big_enough_pocket_beats_a_wall(self):
        self.assertGreater(_doomed(4, 5), _doomed(1, 5))
        self.assertGreater(_doomed(1, 5), DEATH_SCORE)


class PositionTest(unittest.TestCase):
    def test_blocked_covers_both_snakes(self):
        position = Position(
            board=Board.parse(_row("")), mine=Body(((0, 0), (0, 1)), True),
            theirs=Body(((0, 5),), True), food=(),
        )

        self.assertEqual(position.blocked, frozenset({(0, 0), (0, 1), (0, 5)}))

    def test_blocked_is_just_us_when_the_opponent_is_gone(self):
        position = Position(
            board=Board.parse(_row("")), mine=Body(((0, 0),), True), theirs=None,
            food=(),
        )

        self.assertEqual(position.blocked, frozenset({(0, 0)}))

    def test_from_context_reads_both_bodies_head_first(self):
        position = Position.from_context(_context([_row("aaA"), _row(""), _row("Bbb")]))

        self.assertEqual(position.mine.head, (0, 2))
        self.assertEqual(position.theirs.head, (2, 0))


class BestMoveTest(unittest.TestCase):
    def test_heads_for_food_when_nothing_is_at_stake(self):
        context = _context([_row(""), _row(" A  1"), _row("")])

        self.assertEqual(ThreePlySearch().best_move(context), Direction.RIGHT)

    def test_refuses_a_pocket_too_small_for_our_body(self):
        # LEFT is a one-cell dead end with the food inside it; a
        # nine-cell snake cannot fit back out.
        rows = ["|a    |", "|1A   |", "|a    |", "|aaaaa|"]
        context = _context(rows)

        self.assertNotEqual(ThreePlySearch().best_move(context), Direction.LEFT)

    def test_does_not_walk_into_the_corridor_the_opponent_can_seal(self):
        # The board from the logged loss in game 37aa1108: UP has ~200
        # cells beyond it and one once the opponent answers.
        rows = [
            _row(""), _row("      1"), _row("1"), _row(""), _row(""), _row(""),
            _row("    a"), _row("    aaaaaA"), _row("      aa 1"), _row("        B"),
            _row("        b"), _row("bbbbbbbbb"), _row(""), _row(""), _row(""),
        ]
        context = _context(rows, side="B")

        self.assertNotEqual(ThreePlySearch().best_move(context), Direction.UP)

    def test_plays_on_with_no_opponent_left(self):
        context = _context([_row(""), _row(" A  1"), _row("")])
        context = SafetyContext(
            board=context.board, me=context.me, opponent=None, blocked=context.blocked
        )

        self.assertIn(ThreePlySearch().best_move(context), context.safe_moves)


class FoodValueTest(unittest.TestCase):
    """Only the digit we are allowed to eat is worth anything; the rest of
    the board's food is a hazard, not a prize. The term nets our best run
    against theirs -- see game/search.py."""

    def _position(self, rows: list[str], wanted: int = 1, theirs: int | None = None) -> Position:
        # The term nets our run against theirs, so a test about our own
        # side alone drops the opponent rather than picking a digit for
        # them and hoping it doesn't appear on the board.
        position = Position.from_context(_context(rows), wanted)
        if theirs is None:
            return position.replacing(theirs=None)
        return position.replacing(theirs_wanted=theirs)

    def test_nearer_food_is_worth_more_than_farther_food(self):
        near = self._position(["|A1   B|"])
        far = self._position(["|A   1B|"])

        self.assertGreater(_value_of(near), _value_of(far))

    def test_a_run_that_opens_on_our_digit_is_worth_more_than_one_bite(self):
        # The 8 is ours and the 9 follows it -- see game/chain.py.
        one = self._position(["|A8    B|"], wanted=8)
        run = self._position(["|A89   B|"], wanted=8)

        self.assertGreater(_value_of(run), _value_of(one))

    def test_a_board_holding_none_of_our_digit_is_worth_nothing(self):
        # There is no buying in: a run we cannot open is not a run, and
        # the four pieces we may not eat are worth nothing to approach.
        position = self._position(["|A89   B|"], wanted=6)

        self.assertEqual(_value_of(position), 0.0)

    def test_a_lone_digit_we_may_not_eat_is_worth_nothing(self):
        position = self._position(["|A    7 B|"], wanted=1)

        self.assertEqual(_value_of(position), 0.0)

    def test_a_longer_run_beats_a_shorter_one(self):
        short = self._position(["|A45   B|"], wanted=4)
        long_ = self._position(["|A456  B|"], wanted=4)

        self.assertGreater(_value_of(long_), _value_of(short))

    def test_the_wanted_digit_counts_wherever_it_sits_in_the_cycle(self):
        near = self._position(["|A9    B|"], wanted=9)
        far = self._position(["|A    9B|"], wanted=9)

        self.assertGreater(_value_of(near), 0.0)
        self.assertGreater(_value_of(near), _value_of(far))

    def test_a_digit_they_are_nearer_to_but_do_not_want_still_counts(self):
        # They are on a cycle of their own, so a piece we want is usually
        # one they have no reason to take -- conceding it would give up
        # food nobody is contesting.
        position = self._position(["|A    1B|"], wanted=1, theirs=4)

        self.assertGreater(_value_of(position), 0.0)

    def test_a_digit_they_are_nearer_to_and_do_want_nets_against_us(self):
        # The one-in-nine case where the race is real: they are a step
        # from it and we are five, so the board favours them.
        position = self._position(["|A    1B|"], wanted=1, theirs=1)

        self.assertLess(_value_of(position), 0.0)

    def test_taking_a_digit_only_they_want_is_worth_more_than_leaving_it(self):
        # Denial: the 6 is nothing to us and everything to them.
        left = self._position(["|A  6 B|"], wanted=2, theirs=6)
        taken = left.replacing(food=left.without((0, 3)))

        self.assertGreater(_value_of(taken), _value_of(left))

    def test_a_board_with_no_food_is_worth_nothing_rather_than_raising(self):
        position = self._position(["|A     B|"])

        self.assertEqual(_value_of(position), 0.0)


class EatenFoodTest(unittest.TestCase):
    """A bite is scored by `game.sequence` wherever in the tree it is
    taken: the wanted digit pays `digit * 100`, any other costs 500, and
    the cycle moves on either way."""

    def test_taking_the_wanted_digit_pays_the_digit(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 3)
        search = ThreePlySearch()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 300.0)
        self.assertEqual(after.wanted, 4)
        self.assertEqual(after.food, ())

    def test_taking_the_wrong_digit_costs_five_hundred(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 8)
        search = ThreePlySearch()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, -500.0)
        self.assertEqual(after.food, ())

    def test_a_move_that_eats_nothing_leaves_the_cycle_alone(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 3)
        search = ThreePlySearch()

        gained, after = search._advanced(position, Direction.UP)

        self.assertEqual(gained, 0.0)
        self.assertEqual(after.wanted, 3)
        self.assertEqual(after.food, position.food)

    def test_the_follow_up_that_eats_carries_what_it_took(self):
        # `_our_best` is a maximum over the follow-ups, so it can't be
        # worse than the one that takes the digit and banks its worth.
        position = Position.from_context(_context([_row(""), _row(" A1  "), _row("")]), 1)
        search = ThreePlySearch()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 100.0)
        self.assertGreaterEqual(search._our_best(position), gained + search._evaluate(after))

    def test_the_opponent_taking_our_digit_leaves_us_nothing_to_chase(self):
        rows = [_row(""), _row(" A       1B "), _row("")]
        position = Position.from_context(_context(rows), 1)
        search = ThreePlySearch()

        eats = search._after_reply(position, Direction.LEFT)
        passes = search._after_reply(position, Direction.UP)

        self.assertIsNotNone(eats)
        self.assertIsNotNone(passes)
        self.assertLess(eats, passes)


class ReplyValueTest(unittest.TestCase):
    def test_a_reply_that_kills_the_opponent_is_not_one_they_would_play(self):
        # B's head is boxed in by our body on all four sides, so every
        # reply available to it is fatal -- worth the survivor's bonus.
        rows = ["| a   |", "|aBa  |", "| aa  |", "| A   |"]
        position = Position.from_context(_context(rows))
        search = ThreePlySearch()

        self.assertEqual(search._reply_value(position), KILL_SCORE)

    def test_pessimism_shifts_the_score_toward_the_worst_reply(self):
        rows = [_row(""), _row(" A   B"), _row(""), _row("   1")]
        position = Position.from_context(_context(rows))

        hopeful = ThreePlySearch(pessimism=0.0)._reply_value(position)
        fearful = ThreePlySearch(pessimism=1.0)._reply_value(position)

        self.assertLessEqual(fearful, hopeful)


class CoiledBodyRegressionTest(unittest.TestCase):
    """The position from game_Cobra_vs_mibot_winner-Cobra_f91ba6b0.

    Our snake is coiled tightly enough that its body touches itself, so
    walking it by adjacency named the wrong tail (see `game.bodies`).
    Releasing that wrong cell made LEFT -- a one-cell pocket -- look like
    it opened onto 196 cells, and the bot preferred it to RIGHT's 194
    genuinely free ones. It was dead two turns later.
    """

    def _board(self):
        rows = [
            _row(""), _row(""), _row("       1"), _row(""), _row("  1"), _row(""),
            _row("           aa"), _row("          aa"), _row("          aaaaa"),
            _row("          Aaaaa"), _row("   bbb"), _row(" 1 b B  b"),
            _row("   bbbbbb"), _row("   bb"), _row("   bb"),
        ]
        return _context(rows, side="B")

    def test_the_coiled_body_is_not_trusted_to_name_its_own_tail(self):
        self.assertFalse(Position.from_context(self._board()).mine.ordered)

    def test_the_one_cell_pocket_is_scored_as_the_death_it_is(self):
        context = self._board()
        position = Position.from_context(context)
        search = ThreePlySearch()

        self.assertLess(search._value(position, Direction.LEFT), DEATH_SCORE / 2)
        self.assertGreater(search._value(position, Direction.RIGHT), 0)

    def test_the_bot_no_longer_plays_the_move_that_killed_it(self):
        self.assertEqual(ThreePlySearch().best_move(self._board()), Direction.RIGHT)


class ThirdPlyTest(unittest.TestCase):
    """A position from a simulated match (seed 9, 19x17) where looking one
    move further changes the answer.

    Our head sits directly above the opponent's. Stepping DOWN lands on the
    one cell their head can take next, so after their reply we have nowhere
    to go -- but the board *right now* looks roomy, so a search that stops
    at their reply rates it fine. The third ply is what prices it.
    """

    def _board(self) -> SafetyContext:
        rows = [
            _row("1", 17),
            _row("", 17),
            _row("", 17),
            _row("    aaaaaaa", 17),
            _row("    A", 17),
            _row("", 17),
            _row(" 1  Bbbb", 17),
        ] + [_row("", 17) for _ in range(12)]
        return _context(rows, side="A")

    def test_the_fatal_step_has_no_room_left_once_they_answer(self):
        context = self._board()

        self.assertEqual(context.space_after(Direction.DOWN), 0)
        self.assertGreater(context.space_after(Direction.LEFT), 300)

    def test_the_search_does_not_step_onto_the_cell_they_are_taking(self):
        self.assertNotEqual(ThreePlySearch().best_move(self._board()), Direction.DOWN)


class OurBestTest(unittest.TestCase):
    def test_no_legal_follow_up_is_scored_as_the_death_it_is(self):
        # Our head boxed in on all four sides: whatever the opponent just
        # played, we are dead next move.
        rows = ["| a   |", "|aAa  |", "| a  B|", "|     |"]
        position = Position.from_context(_context(rows))

        self.assertEqual(ThreePlySearch()._our_best(position), DEATH_SCORE)


if __name__ == "__main__":
    unittest.main()

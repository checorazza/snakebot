import unittest

from game.bodies import Body
from game.board import TAIL_FOOD, Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import (
    Position,
    Search,
    _crash_score,
    _their_crash_value,
    _doomed,
    _exits,
    _held_multiplier,
    _one_pickup,
    _pickup_value,
    _reach,
    _food_value,
    _stepped,
    _their_reach,
    _their_replies,
)
from game.state import TurnState


NEWLINE = chr(10)


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _value_of(position: Position, decay: float = 0.8) -> float:
    reach = position.board.distances_from(position.mine.head, position.blocked)
    return _food_value(position, reach, _their_reach(position, fenced=False), decay)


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


def _endgame() -> Position:
    """A position with the game already over, so `_death_score` is the
    bare swing and the old expectations still read clearly."""
    return Position.from_context(_context([_row("aaA"), _row(""), _row("Bbb")])).replacing(
        moves_left=0
    )


class DoomedTest(unittest.TestCase):
    """A pocket too small to coil in used to be a deferred death. Under
    v7 it is a deferred crash -- and the crash is also the way out of it,
    since shedding back to three cells frees a snake that fits nowhere."""

    def test_a_pocket_with_no_room_at_all_costs_a_whole_crash(self):
        position = _endgame()

        self.assertEqual(_doomed(position, 0, 5), _crash_score(position))

    def test_a_nearly_big_enough_pocket_beats_a_wall(self):
        position = _endgame()

        self.assertGreater(_doomed(position, 4, 5), _doomed(position, 1, 5))
        self.assertGreater(_doomed(position, 1, 5), _crash_score(position))


class CrashScoreTest(unittest.TestCase):
    """What crashing costs, which since v7 is not a constant: our score
    (all of it the first time, 500 after) plus the tail we hand over at
    100 a cell times *their* multiplier. See `game.crash`."""

    def _position(self, **over) -> Position:
        base = Position.from_context(_context([_row("aaaaaA"), _row(""), _row("Bbb")]))
        return base.replacing(**over)

    def test_the_first_crash_costs_the_whole_score(self):
        position = self._position(my_score=1200, crashed=0, their_multiplier=1)

        # Six cells, so three are shed at 100 each times their x1.
        self.assertEqual(_crash_score(position), -(1200 + 300))

    def test_a_later_crash_costs_five_hundred_instead(self):
        position = self._position(my_score=1200, crashed=1, their_multiplier=1)

        self.assertEqual(_crash_score(position), -(500 + 300))

    def test_with_nothing_banked_and_nothing_to_shed_it_is_nearly_free(self):
        short = Position.from_context(_context([_row("aaA"), _row(""), _row("Bbb")]))
        position = short.replacing(my_score=0, crashed=0)

        # A first crash on a zero score still pays the 500 -- crashing is
        # never a way to clear a debt -- and three cells shed nothing.
        self.assertEqual(_crash_score(position), -500.0)

    def test_a_longer_snake_hands_over_more(self):
        short = _crash_score(self._position(my_score=0, crashed=1))
        long_body = self._position(my_score=0, crashed=1).replacing(
            mine=Body(tuple((0, c) for c in range(9)), True)
        )

        self.assertLess(_crash_score(long_body), short)

    def test_their_multiplier_is_what_prices_the_tail(self):
        cheap = _crash_score(self._position(my_score=0, crashed=1, their_multiplier=1))
        dear = _crash_score(self._position(my_score=0, crashed=1, their_multiplier=5))

        self.assertLess(dear, cheap)

    def test_the_rest_of_the_match_is_not_charged_any_more(self):
        # The old `_death_score` grew with `moves_left`, because a death
        # forfeited every bite left. A crash forfeits one move.
        early = _crash_score(self._position(my_score=400, crashed=1, moves_left=190))
        late = _crash_score(self._position(my_score=400, crashed=1, moves_left=2))

        self.assertEqual(early, late)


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

    def test_fines_are_the_digits_we_may_not_eat(self):
        position = Position.from_context(_context([_row("A 1 7 B")]), 1)

        self.assertEqual(position.fines, frozenset({(0, 4)}))  # the 7; the 1 is the prize


class FencedTest(unittest.TestCase):
    """A pocket whose only way out is across a digit we may not eat is a
    pocket: we never step on one while any other move lives. Room beyond
    the digit counts for what it costs to reach, the 500-point fine --
    unless even that room is too small, which is plain death."""

    def test_the_digits_stay_reachable_for_the_race_even_when_impassable(self):
        # Walling them off outright cut the race down to its first digit.
        # The 2 here is two steps away; the 3 is reached round it, not
        # through it.
        rows = [_row("A 2 3"), _row("")]
        position = Position.from_context(_context(rows), 1).replacing(theirs=None)
        reach = position.board.distances_from(position.mine.head, position.blocked, position.fines)

        self.assertEqual(reach.get((0, 2)), 2)
        self.assertEqual(reach.get((0, 4)), 6)

    def _position(self, rows: list[str]) -> Position:
        position = Position.from_context(_context(rows), 1)
        return position.replacing(theirs=None)

    def test_room_behind_a_wrong_digit_is_worth_the_fine_it_costs(self):
        # Nine cells of snake in a two-cell pocket; the 7 is the only exit
        # and there is plenty of board beyond it.
        rows = ["|aaaa     |", "|A 7      |", "|aaaa     |"]
        fenced = Search()._evaluate(self._position(rows))

        self.assertLess(fenced, 0)
        self.assertGreater(fenced, _crash_score(self._position(rows)))

    def test_the_same_pocket_with_the_digit_removed_is_fine(self):
        rows = ["|aaaa     |", "|A        |", "|aaaa     |"]

        self.assertGreater(Search()._evaluate(self._position(rows)), 0)

    def test_too_little_room_even_past_the_digit_is_death(self):
        # Eleven cells of snake, five of room even after paying the fine.
        rows = ["|aaaaa|", "|A 7  |", "|aaaaa|"]
        position = self._position(rows)

        self.assertLess(Search()._evaluate(position), _crash_score(position) / 2)


class ExitsTest(unittest.TestCase):
    """A leaf is judged with the opponent to move, so a cell beside their
    head is theirs for the asking. Two of the first three arena deaths of
    the race-model bot were an edge run with the opponent one row inside,
    head level with ours: every move forced until the wall, and nothing
    in the flood fill to say so."""

    def test_the_one_exit_they_can_take_first_is_death(self):
        # We are B on the top edge heading left with A one row inside and
        # a column behind: the way forward is ours, the way down is beside
        # A's head. A corridor they can herd us along, not yet a death...
        corridor = Position.from_context(_context(["|  Bbb  |", "|   Aaa |"], side="B"))
        # ...whereas with A's head at (1, 1), beside our only exit, it is.
        doomed = Position.from_context(_context(["|  Bbb  |", "| Aaa   |"], side="B"))

        self.assertFalse(_exits(corridor).doomed)
        self.assertTrue(_exits(corridor).cornered)
        self.assertTrue(_exits(doomed).doomed)
        self.assertEqual(Search()._evaluate(doomed), _crash_score(doomed))

    def test_a_single_exit_the_opponent_is_nowhere_near_is_not_a_corridor(self):
        # A directly below us blocks the way down but can't reach the way
        # forward: one exit, uncontested. Charging for that shape sent the
        # bot up an edge into a real shadow (arena seed 1024).
        position = Position.from_context(_context(["|  Bbb  |", "|  Aaa  |"], side="B"))

        exits = _exits(position)

        self.assertEqual((exits.total, exits.uncontested), (1, 1))
        self.assertFalse(exits.cornered)

    def test_open_ground_is_neither(self):
        position = Position.from_context(_context([_row(""), _row("  aA   B"), _row("")]))

        exits = _exits(position)

        self.assertEqual(exits.total, 3)  # everywhere but back along our body
        self.assertFalse(exits.cornered)
        self.assertFalse(exits.doomed)

    def test_the_corridor_costs_what_the_weight_says(self):
        corridor = Position.from_context(_context(["|  Bbb  |", "|   Aaa |", _row("", 7)], side="B"))

        priced = Search(corridor_weight=40.0)._evaluate(corridor)
        free = Search(corridor_weight=0.0)._evaluate(corridor)

        self.assertAlmostEqual(free - priced, 40.0)

    def test_with_no_opponent_every_exit_is_ours(self):
        position = Position.from_context(_context(["|  Abb  |"])).replacing(theirs=None)

        exits = _exits(position)

        self.assertEqual(exits.total, exits.uncontested)


class EdgeShadowRegressionTest(unittest.TestCase):
    """Arena game 7 of the first 40 (seed 1007, 12x14): we were B on the
    top row heading left with A directly below, and every move from
    column 8 to column 0 was forced. The choice that mattered came
    earlier, when stepping down off the edge was still open; this is the
    shape of it, with the opponent a column behind and one row inside.
    """

    def _board(self) -> SafetyContext:
        rows = [
            _row("    Bbbbbb", 14),
            _row("     Aaaaa", 14),
            _row("", 14),
            _row("", 14),
            _row("      1", 14),
            _row("", 14),
        ]
        return _context(rows, side="B")

    def test_stepping_down_off_the_edge_beats_running_along_it(self):
        self.assertEqual(Search().best_move(self._board()), Direction.DOWN)


class CornerBesideADigitRegressionTest(unittest.TestCase):
    """An arena death (seed 1000, 20x19): we were A, the 3 was edible and
    far away, and the 4 sat in the top-right corner at (2, 18). Standing
    at (0, 17) the bot stepped RIGHT into the corner to wait beside the 4,
    the opponent closed (3, 18) beneath it, and the only move left was
    the 4 itself -- a 500-point bite into a one-cell dead end. The flood
    fill had counted the 4 as an exit the whole way in.
    """

    def _board(self) -> SafetyContext:
        rows = [
            _row("                 A", 19),
            _row("         5       a", 19),
            _row("               aaa4", 19),
            _row("               B", 19),
            _row("               b", 19),
            _row("               b", 19),
        ] + [_row("", 19) for _ in range(12)] + [
            _row("      6", 19),
            _row("         3     7", 19),
        ]
        return _context(rows, side="A")

    def test_the_edible_digit_is_the_three(self):
        self.assertEqual(self._board().wanted, 3)

    def test_the_bot_does_not_step_into_the_corner_beside_the_four(self):
        self.assertEqual(Search().best_move(self._board()), Direction.LEFT)


class BestMoveTest(unittest.TestCase):
    def test_heads_for_food_when_nothing_is_at_stake(self):
        context = _context([_row(""), _row(" A  1"), _row("")])

        self.assertEqual(Search().best_move(context), Direction.RIGHT)

    def test_refuses_a_pocket_too_small_for_our_body(self):
        # LEFT is a one-cell dead end with the food inside it; a
        # nine-cell snake cannot fit back out.
        rows = ["|a    |", "|1A   |", "|a    |", "|aaaaa|"]
        context = _context(rows)

        self.assertNotEqual(Search().best_move(context), Direction.LEFT)

    def test_does_not_walk_into_the_corridor_the_opponent_can_seal(self):
        # The board from the logged loss in game 37aa1108: UP has ~200
        # cells beyond it and one once the opponent answers.
        rows = [
            _row(""), _row("      1"), _row("1"), _row(""), _row(""), _row(""),
            _row("    a"), _row("    aaaaaA"), _row("      aa 1"), _row("        B"),
            _row("        b"), _row("bbbbbbbbb"), _row(""), _row(""), _row(""),
        ]
        context = _context(rows, side="B")

        self.assertNotEqual(Search().best_move(context), Direction.UP)

    def test_plays_on_with_no_opponent_left(self):
        context = _context([_row(""), _row(" A  1"), _row("")])
        context = SafetyContext(
            board=context.board, me=context.me, opponent=None, blocked=context.blocked
        )

        self.assertIn(Search().best_move(context), context.safe_moves)


class FoodValueTest(unittest.TestCase):
    """Only the digit we are allowed to eat is worth anything; the rest of
    the board's food is a hazard, not a prize. The term values the bites
    *we* are predicted to win in the race for the window and nothing else
    -- see game/search.py for why netting the opponent's run off ours
    stopped the bot eating."""

    def _position(self, rows: list[str], wanted: int = 1, contested: bool = False) -> Position:
        # One shared cycle, so the opponent is racing us for the same
        # digit. A test about our own side alone drops them entirely.
        position = Position.from_context(_context(rows), wanted)
        return position if contested else position.replacing(theirs=None)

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

    def test_the_term_is_never_negative_however_the_race_looks(self):
        # It used to net the opponent's run off ours, which made *scoring*
        # read as a loss whenever they were better placed for the next
        # digit -- and the bot stopped eating. See game/search.py.
        position = self._position(["|A    1B|"], wanted=1, contested=True)

        self.assertGreater(_value_of(position), 0.0)

    def test_taking_the_digit_beats_standing_next_to_it(self):
        # The bug that cost 13 of 15 logged matches: being beside the food
        # must never be worth more than eating it.
        beside = self._position(["|A1    B|"], wanted=1, contested=True)
        search = Search()

        gained, after = search._advanced(beside, Direction.RIGHT)

        self.assertEqual(gained, 100.0)
        self.assertGreater(gained + _value_of(after, 0.95), _value_of(beside, 0.95))

    def test_being_nearer_to_the_shared_digit_reads_in_our_favour(self):
        # One cycle, so there is no such thing as a digit only one side
        # wants -- the term is asking who wins the race to it.
        ours = self._position(["|A1     B|"], wanted=1, contested=True)
        theirs = self._position(["|A     1B|"], wanted=1, contested=True)

        self.assertGreater(_value_of(ours), 0.0)
        self.assertGreater(_value_of(ours), _value_of(theirs))

    def test_a_board_with_no_food_is_worth_nothing_rather_than_raising(self):
        position = self._position(["|A     B|"])

        self.assertEqual(_value_of(position), 0.0)


class EatenFoodTest(unittest.TestCase):
    """A bite is scored by `game.sequence` wherever in the tree it is
    taken: the wanted digit pays `digit * 100`, any other costs 500, and
    the cycle moves on either way."""

    def test_taking_the_wanted_digit_pays_the_digit(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 3)
        search = Search()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 300.0)
        self.assertEqual(after.wanted, 4)
        self.assertEqual(after.food, ())

    def test_taking_the_wrong_digit_costs_five_hundred(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 8)
        search = Search()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, -500.0)
        self.assertEqual(after.food, ())

    def test_a_move_that_eats_nothing_leaves_the_cycle_alone(self):
        position = Position.from_context(_context([_row(""), _row(" A3  "), _row("")]), 3)
        search = Search()

        gained, after = search._advanced(position, Direction.UP)

        self.assertEqual(gained, 0.0)
        self.assertEqual(after.wanted, 3)
        self.assertEqual(after.food, position.food)

    def test_the_follow_up_that_eats_carries_what_it_took(self):
        # `_our_best` is a maximum over the follow-ups, so it can't be
        # worse than the one that takes the digit and banks its worth.
        position = Position.from_context(_context([_row(""), _row(" A1  "), _row("")]), 1)
        search = Search()

        gained, after = search._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 100.0)
        self.assertGreaterEqual(search._our_best(position), gained + search._evaluate(after))

    def test_the_opponent_taking_our_digit_leaves_us_nothing_to_chase(self):
        rows = [_row(""), _row(" A       1B "), _row("")]
        position = Position.from_context(_context(rows), 1)
        search = Search()

        eats = search._after_reply(position, Direction.LEFT)
        passes = search._after_reply(position, Direction.UP)

        self.assertIsNotNone(eats)
        self.assertIsNotNone(passes)
        self.assertLess(eats, passes)


class TheirRepliesTest(unittest.TestCase):
    def test_a_wrong_digit_beside_their_head_is_not_a_reply_they_would_make(self):
        # B can step LEFT onto a 7 it may not eat, or UP/DOWN onto free
        # cells: the 7 is a fine, and the average must not count it.
        rows = [_row(""), _row("A    7B"), _row("")]
        position = Position.from_context(_context(rows), 1)

        self.assertNotIn(Direction.LEFT, _their_replies(position))
        self.assertIn(Direction.UP, _their_replies(position))

    def test_the_wanted_digit_beside_their_head_is_a_reply_they_would_make(self):
        rows = [_row(""), _row("A    1B"), _row("")]
        position = Position.from_context(_context(rows), 1)

        self.assertIn(Direction.LEFT, _their_replies(position))

    def test_they_take_the_fine_over_the_wall_when_nothing_else_lives(self):
        # B's only living reply is onto the 7: a wall of A above and
        # below, its own body to the right.
        rows = ["|   a |", "|a 7Bb|", "|  aAb|"]
        position = Position.from_context(_context(rows), 1)

        self.assertEqual(_their_replies(position), [Direction.LEFT])

    def test_a_reply_that_kills_them_is_never_listed(self):
        rows = ["| a   |", "|aBa  |", "| aa  |", "| A   |"]
        position = Position.from_context(_context(rows))

        self.assertEqual(_their_replies(position), [])


class ReplyValueTest(unittest.TestCase):
    def test_every_reply_crashing_is_worth_what_their_crash_pays_us(self):
        # B's head is boxed in by our body on all four sides, so every
        # reply available to it crashes. Not a kill since v7: they pay
        # out of their own score and hand us their tail, and the match
        # carries on (`game.crash`).
        rows = ["| a   |", "|aBa  |", "| aa  |", "| A   |"]
        position = Position.from_context(_context(rows))
        search = Search()

        self.assertEqual(search._reply_value(position), _their_crash_value(position))

    def test_pessimism_shifts_the_score_toward_the_worst_reply(self):
        rows = [_row(""), _row(" A   B"), _row(""), _row("   1")]
        position = Position.from_context(_context(rows))

        hopeful = Search(pessimism=0.0)._reply_value(position)
        fearful = Search(pessimism=1.0)._reply_value(position)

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

    def test_the_one_cell_pocket_is_scored_as_the_crash_it_is(self):
        context = self._board()
        position = Position.from_context(context)
        search = Search()

        self.assertLess(search._value(position, Direction.LEFT), _crash_score(position) / 2)
        self.assertGreater(search._value(position, Direction.RIGHT), 0)

    def test_the_bot_no_longer_plays_the_move_that_killed_it(self):
        self.assertEqual(Search().best_move(self._board()), Direction.RIGHT)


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
        self.assertNotEqual(Search().best_move(self._board()), Direction.DOWN)


class _Recording(Search):
    """A search that remembers how deep each root move was searched."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.rounds = []

    def _value(self, position, direction, rounds=0):
        self.rounds.append(rounds)
        return super()._value(position, direction, rounds)


def _open_board() -> Board:
    """An open board with both heads and nothing else on it -- no food and
    no pickups, so only what is passed in explicitly is priced."""
    return Board.parse(NEWLINE.join([_row(""), _row(" A       B"), _row("")]))


class TailFoodTest(unittest.TestCase):
    """Shed tail (v7). The same cells mean opposite things to the two
    snakes: food to the one whose letter is in the circle, and nothing
    but a cell to wipe for the one that dropped them (`game.crash`)."""

    def _position(self, rows, side="A", **over) -> Position:
        return Position.from_context(_context(rows, side=side)).replacing(**over)

    # A faces a cell of tail food it may eat; B is well away.
    OURS = ["|        |", "|aaA" + TAIL_FOOD["A"] + "   |", "|      bbB|"]
    # ...and the same board with the other letter on it: A's own shed tail.
    THEIRS = ["|        |", "|aaA" + TAIL_FOOD["B"] + "   |", "|      bbB|"]

    def test_eating_ours_pays_a_hundred_times_our_multiplier(self):
        position = self._position(self.OURS, multiplier=3)

        gained, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 300.0)
        self.assertEqual(after.tail_food, frozenset())

    def test_eating_ours_grows_us(self):
        position = self._position(self.OURS)

        _, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(len(after.mine), len(position.mine) + 1)

    def test_it_is_not_part_of_the_cycle(self):
        # No digit changes hands, so the window does not move and there
        # is no wrong-digit fine to dodge.
        position = self._position(self.OURS)

        _, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(after.wanted, position.wanted)

    def test_stepping_on_our_own_shed_tail_pays_nothing(self):
        position = self._position(self.THEIRS)

        gained, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 0.0)
        self.assertEqual(len(after.mine), len(position.mine))

    def test_but_it_does_wipe_it_off_the_board(self):
        # Which is the whole point of the move: they cannot have it now.
        position = self._position(self.THEIRS)

        _, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(after.shed, frozenset())

    def test_their_step_onto_what_we_shed_is_charged_against_us(self):
        # B beside a cell A dropped. Their gain counts against us exactly
        # as their bite does.
        rows = [
            "|          |",
            "|aaA       |",
            "|    " + TAIL_FOOD["B"] + "B    |",
            "|          |",
        ]
        position = self._position(rows, their_multiplier=2)
        search = Search()

        fed = search._after_reply(position, Direction.LEFT)
        ordinary = search._after_reply(position, Direction.DOWN)

        self.assertLess(fed, ordinary)

    def test_their_step_onto_their_own_shed_tail_is_free_to_us(self):
        rows = [
            "|          |",
            "|aaA       |",
            "|    " + TAIL_FOOD["A"] + "B    |",
            "|          |",
        ]
        position = self._position(rows)

        self.assertIsNotNone(Search()._after_reply(position, Direction.LEFT))


class MultiplierTest(unittest.TestCase):
    """A pickup pays 50 now and a step of multiplier for the rest of the
    match -- see game/search.py for why both halves have to be priced."""

    def _context(self, rows: list[str], side: str = "A", **extra) -> SafetyContext:
        state = TurnState(
            game_id="g", turn_token="t", board=Board.parse("\n".join(rows)),
            side=side, score_1=0, score_2=0, remaining_moves=200, **extra,
        )
        return SafetyContext.for_turn(state)

    BESIDE = [_row(""), _row(" AX      B"), _row("1 2 3 4 5")]

    def test_the_pickups_are_read_onto_the_position(self):
        position = Position.from_context(self._context(self.BESIDE))

        self.assertEqual(position.pickups, frozenset({(1, 2)}))

    def test_taking_one_pays_fifty_and_steps_the_multiplier(self):
        position = Position.from_context(self._context(self.BESIDE))

        gained, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 50.0)
        self.assertEqual(after.multiplier, 2)
        self.assertEqual(after.pickups, frozenset())

    def test_taking_one_does_not_grow_the_snake(self):
        position = Position.from_context(self._context(self.BESIDE))

        _, after = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(len(after.mine), len(position.mine))

    def test_a_digit_pays_its_face_value_times_the_multiplier(self):
        rows = [_row(""), _row(" A3      B"), _row("")]
        position = Position.from_context(self._context(rows), 3).replacing(multiplier=4)

        gained, _ = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, 1200.0)

    def test_a_wrong_digit_costs_the_same_however_high_the_multiplier(self):
        rows = [_row(""), _row(" A3      B"), _row("")]
        position = Position.from_context(self._context(rows), 8).replacing(multiplier=6)

        gained, _ = Search()._advanced(position, Direction.RIGHT)

        self.assertEqual(gained, -500.0)

    def test_holding_a_step_is_worth_what_approaching_one_promises(self):
        # The trap this cost a whole game to find: with only an approach
        # term, standing beside a pickup was worth 1838 and taking it 50,
        # so the bot circled one all match. Taking it must win.
        context = self._context(self.BESIDE)

        self.assertEqual(Search().best_move(context), Direction.RIGHT)

    def test_the_held_term_counts_our_steps_against_theirs(self):
        position = Position.from_context(self._context(self.BESIDE))
        level = position.replacing(multiplier=3, their_multiplier=3)
        ahead = position.replacing(multiplier=4, their_multiplier=3)
        behind = position.replacing(multiplier=3, their_multiplier=4)

        self.assertEqual(_held_multiplier(level), 0.0)
        self.assertGreater(_held_multiplier(ahead), 0.0)
        self.assertEqual(_held_multiplier(behind), -_held_multiplier(ahead))

    def test_a_pickup_is_worth_less_the_further_off_it_is(self):
        near = Position.from_context(self._context(self.BESIDE))
        far = Position.from_context(self._context([_row(""), _row(" A      XB"), _row("")]))
        search = Search()

        def worth(position):
            reach = _reach(position, fenced=True)
            return _pickup_value(position, reach, _their_reach(position, True), search._food_decay)

        self.assertGreater(worth(near), worth(far))

    def test_a_pickup_is_worth_only_its_fifty_once_the_game_is_over(self):
        position = Position.from_context(self._context(self.BESIDE)).replacing(moves_left=0)
        reach = _reach(position, fenced=True)

        worth = _pickup_value(position, reach, _their_reach(position, True), 0.9)

        self.assertAlmostEqual(worth, 50.0 * 0.9 ** reach[(1, 2)])

    def test_a_pickup_the_opponent_is_nearer_to_is_theirs(self):
        rows = [_row(""), _row(" A     X B"), _row("")]
        position = Position.from_context(self._context(rows))
        reach = _reach(position, fenced=True)

        worth = _pickup_value(position, reach, _their_reach(position, True), 0.9)

        self.assertEqual(worth, 0.0)

    def test_only_one_pickup_is_ever_conceded_however_near_they_are(self):
        # The bug three logged matches were lost to. Both pickups sit on
        # the opponent's side of the board, so the old valuation wrote off
        # both and left the bot with no reason to walk toward either. They
        # can only take one.
        rows = [_row(""), _row(" A    X XB"), _row("")]
        position = Position.from_context(self._context(rows))
        reach = _reach(position, fenced=True)
        theirs = _their_reach(position, True)

        self.assertTrue(
            all(theirs[cell] < reach[cell] for cell in position.pickups),
            "fixture must have the opponent nearer to both",
        )
        self.assertGreater(_pickup_value(position, reach, theirs, 0.9), 0.0)

    def test_the_conceded_one_is_the_one_they_reach_soonest(self):
        rows = [_row(""), _row(" A    X XB"), _row("")]
        position = Position.from_context(self._context(rows))
        reach = _reach(position, fenced=True)
        theirs = _their_reach(position, True)
        nearest_to_them = min(position.pickups, key=lambda c: theirs[c])
        far = next(c for c in position.pickups if c != nearest_to_them)

        worth = _pickup_value(position, reach, theirs, 0.9)

        # What is left is the one further from them, priced at our own
        # distance to it -- not the one they are about to swallow.
        self.assertAlmostEqual(worth, _one_pickup(position, reach[far], 0.9))

    def test_with_one_pickup_that_they_win_there_is_nothing_left(self):
        rows = [_row(""), _row(" A     X B"), _row("")]
        position = Position.from_context(self._context(rows))

        self.assertEqual(len(position.pickups), 1)
        self.assertEqual(
            _pickup_value(position, _reach(position, True), _their_reach(position, True), 0.9),
            0.0,
        )

    def test_their_pickup_is_charged_against_us(self):
        rows = [_row(""), _row(" A     XB "), _row("")]
        position = Position.from_context(self._context(rows))
        search = Search()

        took = search._after_reply(position, Direction.LEFT)
        passed = search._after_reply(position, Direction.UP)

        self.assertIsNotNone(took)
        self.assertIsNotNone(passed)
        self.assertLess(took, passed)


class DepthTest(unittest.TestCase):
    """Three plies is the floor. `best_move` times that pass and keeps
    adding rounds while the next is projected to fit the budget -- see
    game/search.py."""

    def _context(self) -> SafetyContext:
        return _context([_row(""), _row(" A   1   B"), _row("")])

    def test_a_budget_that_affords_nothing_stops_at_three_plies(self):
        search = _Recording(time_budget=0.0)

        search.best_move(self._context())

        self.assertEqual(set(search.rounds), {0})

    def test_a_generous_budget_searches_deeper(self):
        search = _Recording(time_budget=10.0, max_rounds=2)

        search.best_move(self._context())

        self.assertEqual(sorted(set(search.rounds)), [0, 1, 2])

    def test_max_rounds_caps_the_depth_however_fast_the_clock(self):
        search = _Recording(time_budget=10.0, max_rounds=1)

        search.best_move(self._context())

        self.assertEqual(sorted(set(search.rounds)), [0, 1])

    def test_the_move_is_legal_at_every_depth(self):
        context = self._context()
        for rounds in (0, 1, 2):
            move = Search(time_budget=10.0, max_rounds=rounds).best_move(context)
            self.assertIn(move, context.survivable_moves, rounds)

    def test_a_leaf_with_rounds_left_is_searched_rather_than_judged(self):
        position = Position.from_context(self._context())
        search = Search()

        self.assertEqual(search._deeper(position, 0), search._evaluate(position))
        self.assertEqual(search._deeper(position, 2), search._reply_value(position, 1))

    def test_there_is_nothing_to_search_once_the_opponent_is_gone(self):
        position = Position.from_context(self._context()).replacing(theirs=None)
        search = Search()

        self.assertEqual(search._deeper(position, 3), search._evaluate(position))


class OurBestTest(unittest.TestCase):
    def test_no_legal_follow_up_is_scored_as_the_crash_it_forces(self):
        # Our head boxed in on all four sides: whatever the opponent just
        # played, our next move crashes.
        rows = ["| a   |", "|aAa  |", "| a  B|", "|     |"]
        position = Position.from_context(_context(rows))

        self.assertEqual(Search()._our_best(position), _crash_score(position))


if __name__ == "__main__":
    unittest.main()

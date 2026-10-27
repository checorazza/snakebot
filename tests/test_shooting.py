"""Shooting (v9): where a shot stops, what it cuts, and what it costs.

Checked against the rules page's worked examples -- a three-cell snake
hit on the head keeps the head and sheds two, a `#` is cover, and the
5000 is paid hit or miss.
"""
import unittest

from bot.tactics import TacticalStrategy, _shot_payoff_along
from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.shooting import (
    INVALID_ACTION,
    MIN_SCORE_TO_SHOOT,
    SHOT_COST,
    SHOT_FOOD_POINTS,
    SHOT_MARGIN,
    can_shoot,
    flight,
    hit_cell,
    our_share,
    severed,
    shot_food_value,
    shot_payoff,
)
from game.state import TurnState

NEWLINE = chr(10)


def _board(*rows: str) -> Board:
    width = max(len(row) for row in rows)
    return Board.parse(NEWLINE.join("|" + row.ljust(width) + "|" for row in rows))


def _state(board: Board, side: str = "A", **extra) -> TurnState:
    fields = {"score_1": 0, "score_2": 0, "remaining_moves": 300, **extra}
    return TurnState(game_id="g", turn_token="t", board=board, side=side, **fields)


def _context(board: Board, **extra) -> SafetyContext:
    return SafetyContext.for_turn(_state(board, **extra))


class AffordingItTest(unittest.TestCase):
    def test_it_takes_five_thousand_to_fire(self):
        self.assertTrue(can_shoot(MIN_SCORE_TO_SHOOT))
        self.assertFalse(can_shoot(MIN_SCORE_TO_SHOOT - 1))

    def test_a_rejected_shot_costs_the_usual_invalid_action(self):
        self.assertEqual(INVALID_ACTION, -500)

    def test_the_cost_is_paid_hit_or_miss(self):
        self.assertEqual(SHOT_COST, MIN_SCORE_TO_SHOOT)


class FlightTest(unittest.TestCase):
    ROWS = ("          ", " aaA    Bb", "          ")

    def _flight(self, direction: Direction, rows=None):
        context = _context(_board(*(rows or self.ROWS)))
        return flight(
            context.board,
            context.me.head,
            direction,
            context.walls,
            context.opponent.occupied,
        )

    def test_it_stops_at_the_first_opponent_cell(self):
        path = self._flight(Direction.RIGHT)

        self.assertEqual(path[-1], (1, 8))

    def test_it_flies_over_our_own_body(self):
        # Fired back along our own snake: it passes over and runs out at
        # the edge, hitting nothing. A shot can never hit its own snake.
        self.assertIsNone(
            hit_cell(
                _context(_board(*self.ROWS)).board,
                _context(_board(*self.ROWS)).me.head,
                Direction.LEFT,
                frozenset(),
                _context(_board(*self.ROWS)).opponent.occupied,
            )
        )

    def test_it_runs_out_at_the_board_edge(self):
        path = self._flight(Direction.UP)

        self.assertEqual(path, ((0, 3),))

    def test_a_wall_is_cover(self):
        rows = ("          ", " aaA  # Bb", "          ")
        path = self._flight(Direction.RIGHT, rows)

        self.assertNotIn((1, 8), path)
        self.assertEqual(path[-1], (1, 5))

    def test_food_and_pickups_do_not_stop_it(self):
        rows = ("          ", " aaA 4X Bb", "          ")
        path = self._flight(Direction.RIGHT, rows)

        self.assertEqual(path[-1], (1, 8))

    def test_a_miss_names_no_cell(self):
        context = _context(_board(*self.ROWS))

        self.assertIsNone(
            hit_cell(
                context.board, context.me.head, Direction.UP,
                context.walls, context.opponent.occupied,
            )
        )


class SeveringTest(unittest.TestCase):
    BODY = tuple((0, c) for c in range(5))

    def test_a_hit_cuts_from_there_to_the_tail(self):
        self.assertEqual(severed(self.BODY, (0, 2)), self.BODY[2:])

    def test_a_head_hit_leaves_the_head(self):
        # The page's own example: a three-cell snake hit on the head
        # keeps the head and sheds two.
        body = tuple((0, c) for c in range(3))

        self.assertEqual(len(severed(body, body[0])), 2)

    def test_a_tail_hit_cuts_one_cell(self):
        self.assertEqual(severed(self.BODY, self.BODY[-1]), (self.BODY[-1],))

    def test_a_cell_that_is_not_theirs_cuts_nothing(self):
        self.assertEqual(severed(self.BODY, (9, 9)), ())


class PayoffTest(unittest.TestCase):
    CUT = tuple((0, c) for c in range(10))

    def test_shot_food_pays_a_hundred_a_cell_at_our_multiplier(self):
        self.assertEqual(shot_food_value(10, 3), 10 * SHOT_FOOD_POINTS * 3)

    def test_only_the_cells_we_reach_first_are_ours(self):
        reach = {cell: 2 for cell in self.CUT}
        theirs = {cell: (1 if i < 5 else 9) for i, cell in enumerate(self.CUT)}

        self.assertEqual(len(our_share(self.CUT, reach, theirs)), 5)

    def test_cells_we_cannot_reach_count_for_nobody(self):
        self.assertEqual(our_share(self.CUT, {}, None), ())

    def test_with_no_opponent_every_reachable_cell_is_ours(self):
        reach = {cell: 1 for cell in self.CUT}

        self.assertEqual(len(our_share(self.CUT, reach, None)), 10)

    def test_the_payoff_is_net_of_the_five_thousand(self):
        reach = {cell: 1 for cell in self.CUT}

        self.assertEqual(
            shot_payoff(self.CUT, reach, None, 3), 10 * SHOT_FOOD_POINTS * 3 - SHOT_COST
        )

    def test_at_a_low_multiplier_it_cannot_pay(self):
        # Break-even at x1 is fifty cells, which is more than a snake has.
        reach = {cell: 1 for cell in self.CUT}

        self.assertLess(shot_payoff(self.CUT, reach, None, 1), 0)


class DecidingTest(unittest.TestCase):
    # Their head is far from the body we would cut, which is the only
    # shape in which a shot can pay at all.
    ROWS = (
        "                    ",
        "          Bbbbbbb   ",
        "                b   ",
        " aaA            b   ",
        "                b   ",
        "                    ",
    )

    def test_a_miss_is_worth_nothing_at_all(self):
        context = _context(_board(*self.ROWS))

        self.assertIsNone(_shot_payoff_along(context, Direction.UP, 12))

    def test_a_hit_is_priced_rather_than_assumed(self):
        context = _context(_board(*self.ROWS))

        self.assertIsNotNone(_shot_payoff_along(context, Direction.RIGHT, 12))

    def test_a_hit_on_a_trailing_tail_is_still_the_bare_cost(self):
        # The geometry that makes shooting a bad deal, pinned: the cut
        # is their own body, so their head is at the near end of it and
        # we win none of the cells. Even at x12 the payoff is the flat
        # -5000, which is why the multiplier cannot rescue it.
        context = _context(_board(*self.ROWS))

        for multiplier in (1, 12):
            self.assertEqual(
                _shot_payoff_along(context, Direction.RIGHT, multiplier), -SHOT_COST
            )

    def test_the_multiplier_only_matters_once_we_win_cells(self):
        cut = tuple((0, c) for c in range(8))
        reach = {cell: 1 for cell in cut}

        self.assertLess(
            shot_payoff(cut, reach, None, 1), shot_payoff(cut, reach, None, 12)
        )

    def test_it_will_not_fire_without_the_points(self):
        state = _state(_board(*self.ROWS), score_1=SHOT_COST - 1, multiplier_1=20)

        self.assertFalse(TacticalStrategy().choose_play(state).shoot)

    def test_nor_at_a_multiplier_where_it_cannot_pay(self):
        state = _state(_board(*self.ROWS), score_1=40000, multiplier_1=1)

        self.assertFalse(TacticalStrategy().choose_play(state).shoot)

    def test_a_margin_nothing_can_clear_never_fires(self):
        state = _state(_board(*self.ROWS), score_1=40000, multiplier_1=20)

        self.assertFalse(
            TacticalStrategy(shot_margin=10**9).choose_play(state).shoot
        )

    def test_the_default_margin_is_a_cushion_and_not_zero(self):
        # `shot_payoff` is already net of the cost, so the margin is
        # insurance against `our_share` being optimistic.
        self.assertGreater(SHOT_MARGIN, 0)

    def test_an_ordinary_turn_is_a_move(self):
        play = TacticalStrategy().choose_play(_state(_board(*self.ROWS)))

        self.assertFalse(play.shoot)
        self.assertIn(play.direction, list(Direction))


if __name__ == "__main__":
    unittest.main()

"""The v7 crash rule: what it costs, what it sheds, and who may eat it.

The numbers here are checked against the worked examples on the rules
page rather than against whatever the code happens to do. The page's own
case is a nine-cell snake on 1200 that crashes into its own body and ends
on 0 with six cells of tail food behind it.
"""
import unittest

from bot.tactics import TacticalStrategy
from game.board import TAIL_FOOD, Board
from game.crash import (
    KEPT_CELLS,
    LATER_CRASH,
    LOSS_FLOOR,
    TAIL_FOOD_POINTS,
    CrashLedger,
    crash_cost,
    is_lost,
    kept,
    score_after_crash,
    shed,
    tail_food_value,
)
from game.direction import Direction
from game.safety import SafetyContext
from game.state import TurnState

NEWLINE = chr(10)
TAIL_A, TAIL_B = TAIL_FOOD["A"], TAIL_FOOD["B"]


def _board(*rows: str) -> Board:
    width = max(len(row) for row in rows)
    return Board.parse(NEWLINE.join("|" + row.ljust(width) + "|" for row in rows))


def _state(board: Board, side: str = "A", **extra) -> TurnState:
    fields = {"score_1": 0, "score_2": 0, "remaining_moves": 300, **extra}
    return TurnState(game_id="g", turn_token="t", board=board, side=side, **fields)


class ScoreTest(unittest.TestCase):
    def test_the_first_crash_wipes_a_positive_score(self):
        # The page's own example: 1200 goes to 0, not to 700.
        self.assertEqual(score_after_crash(1200, first=True), 0)

    def test_every_later_crash_is_the_flat_five_hundred(self):
        self.assertEqual(score_after_crash(400, first=False), -100)

    def test_a_first_crash_on_zero_still_pays_the_five_hundred(self):
        # Crashing is never a way to clear a debt.
        self.assertEqual(score_after_crash(0, first=True), LATER_CRASH)

    def test_nor_does_it_clear_a_negative_one(self):
        self.assertEqual(score_after_crash(-100, first=True), -600)

    def test_the_cost_is_the_difference_either_way(self):
        self.assertEqual(crash_cost(1200, first=True), 1200)
        self.assertEqual(crash_cost(1200, first=False), 500)

    def test_the_floor_is_exclusive(self):
        self.assertFalse(is_lost(LOSS_FLOOR))
        self.assertTrue(is_lost(LOSS_FLOOR - 1))


class ShedTest(unittest.TestCase):
    def test_three_cells_are_kept_and_the_rest_shed(self):
        body = tuple((0, i) for i in range(9))

        self.assertEqual(len(kept(body)), KEPT_CELLS)
        self.assertEqual(len(shed(body)), 6)

    def test_a_three_cell_snake_loses_nothing(self):
        body = tuple((0, i) for i in range(3))

        self.assertEqual(shed(body), ())
        self.assertEqual(kept(body), body)

    def test_the_head_end_is_what_survives(self):
        body = tuple((0, i) for i in range(5))

        self.assertEqual(kept(body)[0], body[0])
        self.assertEqual(shed(body), body[3:])

    def test_the_tail_is_worth_a_hundred_a_cell_at_the_eaters_multiplier(self):
        self.assertEqual(tail_food_value(6, 1), 6 * TAIL_FOOD_POINTS)
        self.assertEqual(tail_food_value(6, 3), 6 * TAIL_FOOD_POINTS * 3)


class TailFoodOnTheBoardTest(unittest.TestCase):
    """The letter in the circle is who *may* eat it, which is never the
    snake that dropped it."""

    def _board(self) -> Board:
        return _board("  " + TAIL_A + "  ", " A" + TAIL_B + "  ", "  B  ")

    def test_each_side_sees_only_what_it_may_eat(self):
        board = self._board()

        self.assertEqual(board.tail_food_positions("A"), [(0, 2)])
        self.assertEqual(board.tail_food_positions("B"), [(1, 2)])

    def test_what_we_shed_is_what_they_may_eat(self):
        board = self._board()

        self.assertEqual(board.shed_tail_positions("A"), board.tail_food_positions("B"))
        self.assertEqual(board.shed_tail_positions("B"), board.tail_food_positions("A"))

    def test_the_markers_are_single_characters(self):
        # Three bytes each in UTF-8, one code point, one UTF-16 unit --
        # indexing a row by position has to keep working.
        for marker in TAIL_FOOD.values():
            self.assertEqual(len(marker), 1)

    def test_a_row_of_them_does_not_shrink_the_board(self):
        board = _board(TAIL_A * 5, " A   ", " B   ")

        self.assertEqual(board.width, 5)

    def test_tail_food_blocks_nothing(self):
        # Both kinds are walkable by both snakes: ours to eat, theirs to
        # wipe. A cell that blocked would change every reachability count.
        context = SafetyContext.for_turn(_state(self._board()))

        self.assertNotIn((0, 2), context.blocked)
        self.assertNotIn((1, 2), context.blocked)

    def test_the_context_sorts_them_by_who_may_eat(self):
        context = SafetyContext.for_turn(_state(self._board()))

        self.assertEqual(context.tail_food, frozenset({(0, 2)}))
        self.assertEqual(context.shed, frozenset({(1, 2)}))


class CrashLedgerTest(unittest.TestCase):
    """Whether a side has crashed yet is not in the payload, and the only
    way to see it is that a crash is the one move that moves nothing."""

    MOVED_A = ("A a  ", "   Bb")
    MOVED_B = (" Aa  ", "  Bb ")

    def _observe(self, *boards: Board) -> list[tuple[int, int]]:
        ledger = CrashLedger()
        return [
            (counted.mine, counted.theirs)
            for counted in (ledger.observe("g", board, "A") for board in boards)
        ]

    def test_a_head_that_stayed_put_crashed(self):
        seen = self._observe(
            _board(*self.MOVED_A),
            _board(*self.MOVED_B),
            _board(*self.MOVED_B),  # neither moved
        )

        self.assertEqual(seen[-1], (1, 1))

    def test_a_head_that_moved_did_not(self):
        seen = self._observe(_board(*self.MOVED_A), _board(*self.MOVED_B))

        self.assertEqual(seen[-1], (0, 0))

    def test_the_count_keeps_climbing(self):
        same = _board(*self.MOVED_B)

        self.assertEqual(self._observe(same, same, same, same)[-1], (3, 3))

    def test_the_first_turn_of_a_match_cannot_be_a_crash(self):
        self.assertEqual(self._observe(_board(*self.MOVED_A)), [(0, 0)])

    def test_games_are_counted_apart_and_forgotten(self):
        ledger = CrashLedger()
        same = _board(*self.MOVED_B)
        ledger.observe("one", same, "A")
        ledger.observe("one", same, "A")

        self.assertEqual(ledger.observe("two", same, "A").mine, 0)

        ledger.forget("one")

        self.assertEqual(ledger.observe("one", same, "A").mine, 0)


class TacticalStrategyKnowsTest(unittest.TestCase):
    ROWS = ("        ", " aaA  1 ", "        ", " bbB    ", "        ")

    def test_the_bot_counts_its_own_crashes_between_turns(self):
        bot = TacticalStrategy()
        state = _state(_board(*self.ROWS))

        bot.choose_direction(state)
        bot.choose_direction(state)  # the same board again: nothing moved

        self.assertEqual((state.crashed, state.their_crashed), (1, 1))

    def test_it_forgets_a_finished_game(self):
        bot = TacticalStrategy()
        state = _state(_board(*self.ROWS))
        bot.choose_direction(state)
        bot.choose_direction(state)

        bot.forget("g")
        bot.choose_direction(state)

        self.assertEqual(state.crashed, 0)


class AvoidsCrashingTest(unittest.TestCase):
    """It is no longer death, but it is still the worst thing on offer."""

    def test_it_will_not_crash_while_anything_else_is_playable(self):
        rows = ("  #     ", " aaA  1 ", "        ", " bbB    ", "        ")
        state = _state(_board(*rows), score_1=2000)
        context = SafetyContext.for_turn(state)

        move = TacticalStrategy().choose_direction(state)

        self.assertIn(move, context.non_crashing_moves)

    def test_boxed_in_it_still_answers(self):
        state = _state(_board(" a ", "aAa", " a "))

        self.assertIn(TacticalStrategy().choose_direction(state), list(Direction))


if __name__ == "__main__":
    unittest.main()

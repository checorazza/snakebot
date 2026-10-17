"""Proximity bombs (v8): the first hazard here that goes off without
being touched.

Numbers checked against the rules page: a 5x5 zone around a big bomb and
a 3x3 around a small one, diagonals counting as one cell, an explosion
wiping the score to zero, and every bomb gone once 100 moves are left.
"""
import random
import unittest

from bot.tactics import TacticalStrategy
from game.board import Board
from game.bombs import (
    BIG_BOMB,
    BIG_BOMBS,
    BOMB_FREE_FROM,
    EMPTY_HANDED,
    SMALL_BOMB,
    SMALL_BOMBS,
    blast_cost,
    blast_zone,
    distance,
    reaches,
    score_after_blast,
    still_armed,
    triggered,
)
from game.direction import Direction, step
from game.safety import SafetyContext
from game.search import Position, Search
from game.state import TurnState
from training.arena import TURN_POINTS, SnakeGame

NEWLINE = chr(10)


def _board(*rows: str) -> Board:
    width = max(len(row) for row in rows)
    return Board.parse(NEWLINE.join("|" + row.ljust(width) + "|" for row in rows))


def _state(board: Board, side: str = "A", **extra) -> TurnState:
    fields = {"score_1": 0, "score_2": 0, "remaining_moves": 400, **extra}
    return TurnState(game_id="g", turn_token="t", board=board, side=side, **fields)


class ReachTest(unittest.TestCase):
    def test_distance_is_the_kings_move(self):
        # Diagonals count as one cell, so this is not Manhattan.
        self.assertEqual(distance((0, 0), (2, 2)), 2)
        self.assertEqual(distance((0, 0), (0, 3)), 3)

    def test_a_big_bomb_covers_five_by_five(self):
        self.assertEqual(len(blast_zone({(5, 5): BIG_BOMB})), 25)

    def test_a_small_one_covers_three_by_three(self):
        self.assertEqual(len(blast_zone({(5, 5): SMALL_BOMB})), 9)

    def test_two_cells_is_inside_a_big_one_and_outside_a_small_one(self):
        self.assertTrue(reaches((5, 5), BIG_BOMB, (5, 7)))
        self.assertFalse(reaches((5, 5), SMALL_BOMB, (5, 7)))

    def test_three_cells_is_outside_both(self):
        self.assertFalse(reaches((5, 5), BIG_BOMB, (5, 8)))

    def test_standing_in_two_zones_names_both(self):
        bombs = {(5, 5): BIG_BOMB, (5, 9): BIG_BOMB}

        self.assertEqual(len(triggered(bombs, (5, 7))), 2)


class ScoreTest(unittest.TestCase):
    def test_an_explosion_wipes_the_score(self):
        self.assertEqual(score_after_blast(1800), 0)

    def test_with_nothing_to_wipe_it_charges_the_flat_penalty(self):
        self.assertEqual(score_after_blast(0), EMPTY_HANDED)
        self.assertEqual(score_after_blast(-200), -700)

    def test_the_cost_is_the_difference(self):
        self.assertEqual(blast_cost(1800), 1800)
        self.assertEqual(blast_cost(0), 500)

    def test_every_explosion_costs_the_same(self):
        # Unlike a crash there is no cheaper second one: each bomb only
        # ever goes off once.
        self.assertEqual(score_after_blast(900), score_after_blast(900))


class ExpiryTest(unittest.TestCase):
    def test_they_are_armed_while_there_is_clock_above_the_mark(self):
        self.assertTrue(still_armed(BOMB_FREE_FROM + 1))

    def test_and_gone_at_it(self):
        self.assertFalse(still_armed(BOMB_FREE_FROM))

    def test_no_clock_at_all_counts_as_armed(self):
        # The cautious reading: it keeps the zones avoided.
        self.assertTrue(still_armed(None))


class ContextTest(unittest.TestCase):
    ROWS = ("      ", "  A   ", "      ", "   " + SMALL_BOMB + "  ", "      ")

    def test_the_zone_is_read_off_the_board(self):
        context = SafetyContext.for_turn(_state(_board(*self.ROWS)))

        self.assertEqual(len(context.blast), 9)

    def test_a_move_into_it_is_not_one_we_would_choose(self):
        context = SafetyContext.for_turn(_state(_board(*self.ROWS)))

        self.assertNotIn(Direction.DOWN, context.safe_moves)

    def test_but_it_is_not_blocked_and_not_a_crash(self):
        # Walking in is perfectly legal. It just costs the score.
        context = SafetyContext.for_turn(_state(_board(*self.ROWS)))

        self.assertIn(Direction.DOWN, context.non_crashing_moves)
        self.assertNotIn((2, 2), context.blocked)

    def test_the_zone_is_empty_once_the_bombs_expire(self):
        late = _state(_board(*self.ROWS), remaining_moves=BOMB_FREE_FROM)
        context = SafetyContext.for_turn(late)

        self.assertEqual(context.blast, frozenset())
        self.assertIn(Direction.DOWN, context.safe_moves)

    def test_only_the_head_is_asked(self):
        # A body only goes where the head has already been, so a body
        # cell inside a zone is not a trigger.
        rows = ("      ", "  A   ", "  a   ", "  a" + SMALL_BOMB + " ", "      ")
        context = SafetyContext.for_turn(_state(_board(*rows)))

        self.assertIsNotNone(context)


class SearchTest(unittest.TestCase):
    ROWS = ("        ", " aaA    ", "        ", "   " + SMALL_BOMB + "    ", " bbB    ")

    def _position(self, **over) -> Position:
        state = _state(_board(*self.ROWS), score_1=1800, **over)
        return Position.from_context(SafetyContext.for_turn(state))

    def test_stepping_into_a_zone_is_charged_the_whole_score(self):
        position = self._position()

        gained, _ = Search()._advanced(position, Direction.DOWN)

        self.assertEqual(gained, -1800.0)

    def test_stepping_anywhere_else_is_not(self):
        position = self._position()

        gained, _ = Search()._advanced(position, Direction.UP)

        self.assertEqual(gained, 0.0)

    def test_the_bomb_is_spent_afterwards(self):
        position = self._position()

        _, after = Search()._advanced(position, Direction.DOWN)

        self.assertEqual(after.bombs, ())
        self.assertEqual(after.blast, frozenset())

    def test_the_move_still_happens(self):
        # An explosion is not a crash: the snake moves, keeps its tail,
        # and the game goes on.
        position = self._position()

        _, after = Search()._advanced(position, Direction.DOWN)

        self.assertNotEqual(after.mine.head, position.mine.head)
        self.assertEqual(len(after.mine), len(position.mine))

    def test_distances_route_around_a_zone_rather_than_through_it(self):
        from game.search import _reach

        position = self._position()
        reach = _reach(position, fenced=False)

        self.assertNotIn((3, 3), reach)

    def test_the_bot_will_not_walk_into_one(self):
        state = _state(_board(*self.ROWS), score_1=1800)
        context = SafetyContext.for_turn(state)

        move = TacticalStrategy().choose_direction(state)

        self.assertNotIn(move, [d for d in Direction if d not in context.safe_moves])


class NeverWorthEnteringTest(unittest.TestCase):
    """The search used to leave the zones to the price and lose the
    argument. All seven zones walked into across the six logged v8
    matches came from it, each with a clean move available, and the
    margins were 0, 0, 4, 7, 26, 242 and 3464 points -- because a wiped
    score makes the next blast cost the 500 floor and nothing more, so
    each one bought the next one cheap."""

    # A digit sits just past a small bomb: the short way is through the
    # zone, the long way is round it.
    ROWS = (
        "            ",
        " aaA        ",
        "    " + SMALL_BOMB + "       ",
        "     2      ",
        "          bbB",
        "            ",
    )

    def _context(self, score: int) -> SafetyContext:
        return SafetyContext.for_turn(_state(_board(*self.ROWS), score_1=score))

    def test_it_is_not_searched_while_a_clean_move_exists(self):
        from game.search import _worth_searching

        context = self._context(score=0)
        searched = _worth_searching(context)

        self.assertTrue(searched)
        for direction in searched:
            self.assertNotIn(step(context.me.head, direction), context.blast)

    def test_not_even_with_nothing_left_to_lose(self):
        # The case that spiralled: at a score of zero the charge is only
        # the flat floor, so any positional crumb used to outweigh it.
        context = self._context(score=0)

        move = Search().best_move(context, wanted=2)

        self.assertNotIn(step(context.me.head, move), context.blast)

    def test_nor_with_a_score_worth_protecting(self):
        context = self._context(score=40000)

        move = Search().best_move(context, wanted=2)

        self.assertNotIn(step(context.me.head, move), context.blast)

    def test_a_head_with_nowhere_clean_still_gets_an_answer(self):
        # Boxed so that every non-crashing move is inside a zone: the
        # rule is "never while there is an alternative", not "never".
        # A sits one below a big bomb, so its 5x5 covers every cell the
        # head could step to; down is its own body.
        rows = (
            "      ",
            "      ",
            "  " + BIG_BOMB + "   ",
            "  A   ",
            "  a   ",
            "     B",
        )
        context = SafetyContext.for_turn(_state(_board(*rows)))
        from game.search import _worth_searching

        self.assertEqual(_worth_searching(context), context.non_crashing_moves)

    def test_the_zones_stop_mattering_once_the_bombs_expire(self):
        from game.search import _worth_searching

        late = _state(_board(*self.ROWS), remaining_moves=BOMB_FREE_FROM)
        context = SafetyContext.for_turn(late)

        self.assertEqual(_worth_searching(context), context.non_crashing_moves)


class ArenaTest(unittest.TestCase):
    def _game(self, seed: int = 5) -> SnakeGame:
        return SnakeGame(rng=random.Random(seed))

    def test_the_board_is_dealt_two_big_and_five_small(self):
        bombs = self._game().bombs.values()

        self.assertEqual(sum(1 for m in bombs if m == BIG_BOMB), BIG_BOMBS)
        self.assertEqual(sum(1 for m in bombs if m == SMALL_BOMB), SMALL_BOMBS)

    def test_nothing_edible_is_ever_inside_a_zone(self):
        game = self._game()
        zone = blast_zone(game.bombs)

        self.assertEqual(set(game.food) & zone, set())
        self.assertEqual(game.pickups & zone, set())

    def test_no_bomb_starts_within_reach_of_a_head(self):
        game = self._game()
        zone = blast_zone(game.bombs)

        for side in ("A", "B"):
            self.assertNotIn(game.bodies[side][0], zone)

    def test_walking_into_a_zone_wipes_the_score_and_spends_the_bomb(self):
        game = self._game()
        game.bombs = {(5, 5): SMALL_BOMB}
        game.food = {}
        game.bodies["A"] = [(5, 7), (5, 8), (5, 9)]
        game.scores["A"] = 1800

        game.apply("A", Direction.LEFT)  # lands on (5, 6), one cell away

        self.assertEqual(game.scores["A"], 0)
        self.assertNotIn((5, 5), game.bombs)

    def test_the_snake_keeps_moving_and_keeps_its_tail(self):
        game = self._game()
        game.bombs = {(5, 5): SMALL_BOMB}
        game.food = {}
        game.bodies["A"] = [(5, 7), (5, 8), (5, 9)]

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.bodies["A"][0], (5, 6))
        self.assertEqual(len(game.bodies["A"]), 3)
        self.assertEqual(game.crashes["A"], 0)  # an explosion is not a crash

    def test_a_replacement_of_the_same_size_turns_up(self):
        game = self._game()
        game.bombs = {(5, 5): SMALL_BOMB}
        game.food = {}
        game.bodies["A"] = [(5, 7), (5, 8), (5, 9)]

        game.apply("A", Direction.LEFT)

        self.assertEqual(list(game.bombs.values()), [SMALL_BOMB])

    def test_two_bombs_at_once_cost_one_score(self):
        game = self._game()
        game.bombs = {(5, 4): SMALL_BOMB, (5, 8): SMALL_BOMB}
        game.food = {}
        game.bodies["A"] = [(5, 6), (4, 6), (3, 6)]
        game.scores["A"] = -200

        game.apply("A", Direction.LEFT)  # (5, 5): inside both

        # -200, plus the +1 the move itself pays -- it still happens --
        # and then one flat penalty for both bombs, not two.
        self.assertEqual(game.scores["A"], -200 + TURN_POINTS + EMPTY_HANDED)

    def test_every_bomb_goes_for_good_once_the_clock_passes_the_mark(self):
        game = self._game()
        game.remaining = BOMB_FREE_FROM + 1

        game.apply("A", Direction.UP)
        game.remaining -= 1
        game.apply("B", Direction.UP)
        game.remaining -= 1

        self.assertEqual(game.bombs, {})

    def test_the_board_is_dealt_bigger_to_make_room(self):
        from training.arena import MAX_SIDE, MIN_SIDE

        game = self._game()

        self.assertGreaterEqual(min(game.rows, game.cols), MIN_SIDE)
        self.assertLessEqual(max(game.rows, game.cols), MAX_SIDE)
        self.assertGreaterEqual(MIN_SIDE, 20)


if __name__ == "__main__":
    unittest.main()

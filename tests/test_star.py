"""The star (v10): fifty turns in which nothing costs anything.

The dangerous half of this rule is not the invincibility, it is that an
invincible snake is drawn with its case inverted. Reading one the old
way does not raise -- it just returns a body cell where the head should
be -- so most of what is pinned here is that the flag reaches every
reader that needs it.
"""
import random
import unittest

from game.board import STAR_MARKER, Board
from game.direction import Direction
from game.safety import SafetyContext
from game.search import Position, Search, _crash_score, _star_value
from game.snake import locate, markers
from game.star import (
    FIRST_STAR_ROUND,
    FRENZY_FROM,
    FRENZY_STARS,
    STAR_POINTS,
    STAR_TURNS,
    after_a_turn,
    after_eating,
    distance,
    fair_cells,
    in_frenzy,
    is_invincible,
    stars_wanted,
)
from game.state import TurnState
from training.arena import SnakeGame

NEWLINE = chr(10)


def _rows(*rows: str) -> str:
    width = max(len(row) for row in rows)
    return NEWLINE.join("|" + row.ljust(width) + "|" for row in rows)


def _state(*rows: str, side: str = "A", **extra) -> TurnState:
    payload = {
        "game_id": "g", "turn_token": "t", "board": _rows(*rows), "side": side,
        "score_1": 0, "score_2": 0, "remaining_moves": 300, **extra,
    }
    return TurnState.from_event_data(payload)


class CountingTest(unittest.TestCase):
    def test_a_star_buys_fifty_turns(self):
        self.assertEqual(after_eating(0), STAR_TURNS)

    def test_a_second_star_restarts_rather_than_adds(self):
        self.assertEqual(after_eating(STAR_TURNS - 1), STAR_TURNS)

    def test_every_turn_counts_down(self):
        self.assertEqual(after_a_turn(STAR_TURNS), STAR_TURNS - 1)

    def test_it_stops_at_nothing_left(self):
        self.assertEqual(after_a_turn(0), 0)

    def test_one_turn_left_still_counts(self):
        self.assertTrue(is_invincible(1))
        self.assertFalse(is_invincible(0))


class ScheduleTest(unittest.TestCase):
    def test_the_frenzy_starts_with_a_hundred_moves_left(self):
        self.assertFalse(in_frenzy(FRENZY_FROM + 1))
        self.assertTrue(in_frenzy(FRENZY_FROM))

    def test_one_star_normally_and_ten_in_the_frenzy(self):
        self.assertEqual(stars_wanted(300), 1)
        self.assertEqual(stars_wanted(FRENZY_FROM), FRENZY_STARS)

    def test_a_board_with_no_clock_is_not_in_the_frenzy(self):
        self.assertFalse(in_frenzy(None))


class PlacementTest(unittest.TestCase):
    """Placed the same distance from both heads, which is what makes it
    a race and not a gift."""

    def test_the_distance_is_manhattan_and_not_the_kings_move(self):
        # The bombs use max(|dr|, |dc|); the star does not.
        self.assertEqual(distance((0, 0), (2, 2)), 4)

    def test_every_candidate_is_the_same_distance_from_both(self):
        free = [(r, c) for r in range(7) for c in range(7)]
        heads = ((0, 0), (6, 6))  # parities match, so exact ties exist

        for cell in fair_cells(free, heads):
            self.assertEqual(distance(cell, heads[0]), distance(cell, heads[1]))

    def test_a_parity_that_cannot_tie_gets_the_smallest_head_start(self):
        # (0,0) sums to 0 and (0,5) to 5: no cell is an exact tie, so the
        # best on offer is one step, and the rule's "as close as the
        # board allows" has to mean that.
        free = [(r, c) for r in range(6) for c in range(6)]
        heads = ((0, 0), (0, 5))

        gaps = {
            abs(distance(cell, heads[0]) - distance(cell, heads[1]))
            for cell in fair_cells(free, heads)
        }

        self.assertEqual(gaps, {1})

    def test_the_nearest_tied_cells_win(self):
        free = [(r, c) for r in range(7) for c in range(7)]
        heads = ((0, 0), (6, 6))
        chosen = fair_cells(free, heads)

        self.assertEqual({distance(cell, heads[0]) for cell in chosen}, {6})

    def test_nothing_free_means_nowhere_to_put_it(self):
        self.assertEqual(fair_cells([], ((0, 0), (0, 5))), [])


class InvertedSnakeTest(unittest.TestCase):
    """The failure that would not announce itself."""

    def test_the_markers_swap(self):
        self.assertEqual(markers("A"), ("A", "a"))
        self.assertEqual(markers("A", invincible=True), ("a", "A"))

    def test_an_inverted_snake_is_read_from_its_lowercase_head(self):
        board = Board.parse(_rows("AAa  "))

        self.assertEqual(locate(board, "A", invincible=True).head, (0, 2))

    def test_and_the_old_reading_quietly_picks_a_body_cell(self):
        board = Board.parse(_rows("AAa  "))

        self.assertEqual(locate(board, "A").head, (0, 0))

    def test_either_way_the_whole_snake_is_found(self):
        board = Board.parse(_rows("AAa  "))

        self.assertEqual(len(locate(board, "A", invincible=True).occupied), 3)

    def test_the_context_uses_the_counter_from_the_payload(self):
        context = SafetyContext.for_turn(
            _state("AAa  ", "  bbB", invincible_1=40, board_size="2x5")
        )

        self.assertTrue(context.untouchable)
        self.assertEqual(context.me.head, (0, 2))

    def test_and_reads_the_rival_the_same_way(self):
        context = SafetyContext.for_turn(
            _state("aaA  ", "  BBb", invincible_2=40, board_size="2x5")
        )

        self.assertEqual(context.opponent.head, (1, 4))


class FreeCrashTest(unittest.TestCase):
    ROWS = ("        ", " aaA    ", "        ", " bbB    ")

    def _position(self, **over) -> Position:
        state = _state(*self.ROWS, score_1=20000, multiplier_1=6, board_size="4x8")
        return Position.from_context(SafetyContext.for_turn(state)).replacing(**over)

    def test_a_crash_costs_the_score_without_a_star(self):
        self.assertLess(_crash_score(self._position()), -10000)

    def test_and_barely_a_turn_with_one(self):
        cheap = _crash_score(self._position(invincible=40))

        self.assertGreater(cheap, -1000)
        self.assertLess(cheap, 0)

    def test_their_crash_is_worth_nothing_while_they_hold_one(self):
        from game.search import _their_crash_value

        self.assertEqual(_their_crash_value(self._position(their_invincible=40)), 0.0)


class RammingTest(unittest.TestCase):
    def test_running_into_the_rival_is_named_separately(self):
        context = SafetyContext.for_turn(
            _state("     ", "AAa  ", "  bbB", "     ", invincible_1=40, board_size="4x5")
        )

        self.assertEqual(context.ramming_moves, [Direction.DOWN])

    def test_without_a_star_there_is_no_ramming(self):
        context = SafetyContext.for_turn(
            _state("     ", "aaA  ", "  bbB", "     ", board_size="4x5")
        )

        self.assertEqual(context.ramming_moves, [])


class ValuingTest(unittest.TestCase):
    ROWS = ("          ", " aaA " + STAR_MARKER + "   ", "          ", " bbB      ")

    def _position(self, **over) -> Position:
        state = _state(*self.ROWS, score_1=20000, multiplier_1=6, board_size="4x10")
        return Position.from_context(SafetyContext.for_turn(state)).replacing(**over)

    def test_eating_one_pays_like_loose_food_and_grows_us(self):
        position = self._position()
        search = Search()
        gained, after = search._advanced(position, Direction.RIGHT)
        gained2, after2 = search._advanced(after, Direction.RIGHT)

        self.assertEqual(gained2, float(STAR_POINTS * position.multiplier))
        self.assertEqual(len(after2.mine), len(after.mine) + 1)

    def test_and_sets_the_counter_to_fifty(self):
        position = self._position()
        search = Search()
        _, after = search._advanced(position, Direction.RIGHT)
        _, after2 = search._advanced(after, Direction.RIGHT)

        self.assertEqual(after2.invincible, STAR_TURNS)

    def test_holding_cover_is_worth_more_than_holding_none(self):
        held = _star_value(self._position(invincible=STAR_TURNS, stars=frozenset()), {}, None, 0.9)
        bare = _star_value(self._position(stars=frozenset()), {}, None, 0.9)

        self.assertGreater(held, bare)

    def test_their_cover_counts_against_us(self):
        theirs = _star_value(
            self._position(their_invincible=STAR_TURNS, stars=frozenset()), {}, None, 0.9
        )

        self.assertLess(theirs, 0)

    def test_a_star_is_worth_more_the_nearer_it_is(self):
        position = self._position()
        near = _star_value(position, {cell: 1 for cell in position.stars}, None, 0.9)
        far = _star_value(position, {cell: 12 for cell in position.stars}, None, 0.9)

        self.assertGreater(near, far)


class ArenaTest(unittest.TestCase):
    def _game(self, seed: int = 5) -> SnakeGame:
        return SnakeGame(rng=random.Random(seed))

    def test_no_star_is_on_the_board_at_the_start(self):
        self.assertEqual(self._game().stars, set())

    def test_one_turns_up_once_the_first_rounds_have_passed(self):
        game = self._game()
        for _ in range(FIRST_STAR_ROUND + 1):
            game._round_passed()
            game._round_passed()

        self.assertEqual(len(game.stars), 1)

    def test_it_lands_the_same_distance_from_both_heads(self):
        game = self._game()
        for _ in range(FIRST_STAR_ROUND + 1):
            game._round_passed()
            game._round_passed()
        star = next(iter(game.stars))
        heads = (game.bodies["A"][0], game.bodies["B"][0])

        # Within one step: an exact tie is impossible whenever the two
        # heads' (row + col) parities differ, which the starting
        # position often arranges. See `game.star.fair_cells`.
        self.assertLessEqual(
            abs(distance(star, heads[0]) - distance(star, heads[1])), 1
        )

    def test_there_is_none_while_a_snake_is_invincible(self):
        game = self._game()
        game.stars = {(5, 5)}
        game.invincible["A"] = 10

        game._round_passed()
        game._round_passed()

        self.assertEqual(game.stars, set())

    def test_the_frenzy_fills_the_board(self):
        game = self._game()
        game.remaining = FRENZY_FROM

        game._round_passed()
        game._round_passed()

        self.assertEqual(len(game.stars), FRENZY_STARS)

    def test_eating_one_feeds_grows_and_covers(self):
        game = self._game()
        game.food = {}
        game.bodies["A"] = [(5, 5), (5, 6), (5, 7)]
        game.stars = {(5, 4)}
        game.multipliers["A"] = 4
        game.scores["A"] = 0

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.scores["A"], STAR_POINTS * 4)
        self.assertEqual(len(game.bodies["A"]), 4)
        self.assertEqual(game.invincible["A"], STAR_TURNS)

    def test_a_crash_while_invincible_costs_nothing(self):
        game = self._game()
        game.scores["A"] = 9000
        game.invincible["A"] = 30
        game.bodies["A"] = [(5, 5), (5, 6), (5, 7), (5, 8)]

        game.apply("A", Direction.RIGHT)  # straight back into its own neck

        self.assertEqual(game.scores["A"], 9000)
        self.assertEqual(len(game.bodies["A"]), 4)
        self.assertEqual(game.crashes["A"], 0)
        self.assertEqual(game.tail_food, {})

    def test_ramming_the_rival_cuts_it_for_free(self):
        game = self._game()
        game.food = {}
        game.invincible["A"] = 30
        game.bodies["A"] = [(5, 5), (5, 6), (5, 7)]
        game.bodies["B"] = [(3, 4), (4, 4), (5, 4), (6, 4)]
        game.scores["B"] = 7000
        game.shot_food.clear()
        game.bombs.clear()  # a cut inside a blast zone never becomes food

        game.apply("A", Direction.LEFT)  # into B's body at (5, 4)

        self.assertEqual(len(game.bodies["B"]), 2)
        self.assertEqual(game.scores["B"], 7000)
        self.assertIn((5, 4), game.shot_food)

    def test_a_turn_spends_a_turn_of_cover(self):
        game = self._game()
        game.invincible["A"] = 10

        from bot.strategy import Play

        game.play("A", Play(Direction.UP))

        self.assertEqual(game.invincible["A"], 9)

    def test_the_board_draws_an_invincible_snake_inverted(self):
        game = self._game()
        game.invincible["A"] = 10
        head_marker, body_marker = markers("A", invincible=True)
        rendered = game.render()

        self.assertIn(head_marker, rendered)
        self.assertIn(body_marker, rendered)


if __name__ == "__main__":
    unittest.main()

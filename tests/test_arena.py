import contextlib
import io
import random
import unittest
from collections import Counter

from bot.strategy import Strategy
from game.crash import LOSS_FLOOR
from game.direction import Direction
from game.sequence import following, window_start
from training.arena import (
    FOOD_ON_BOARD,
    MAX_COPIES,
    MIN_COPIES,
    MAX_SIDE,
    MIN_SIDE,
    TOTAL_MOVES,
    TURN_POINTS,
    GameResult,
    MatchResult,
    SnakeGame,
    main,
    play,
    run_match,
)


def _towards(game: SnakeGame, cell: tuple[int, int]) -> Direction:
    """A direction stepping A's head straight onto `cell`."""
    game.bodies["A"] = [(cell[0] + 1, cell[1]), (cell[0] + 2, cell[1])]
    return Direction.UP


def _game(seed: int = 0, rows: int = 15, cols: int = 15, bombs: bool = False) -> SnakeGame:
    """A fixed 15x15 by default -- the shape every logged match used, so
    the expectations below stay readable. Size dealing is covered by
    `BoardSizeTest`.

    Bombs off unless a test is about them. They are real and dealt by
    `__post_init__`, but a blast wipes a score to zero from two cells
    away, which turns every unrelated expectation about points into a
    coin flip. `BombTest` is where they are switched on."""
    game = SnakeGame(rng=random.Random(seed), rows=rows, cols=cols)
    if not bombs:
        game.bombs.clear()
    return game


class _Fixed(Strategy):
    """A strategy that plays a fixed cycle of moves, for scripted games.

    Inherits `Strategy` for `choose_play`, which is what `play` asks for
    since v9 made a turn more than a direction."""

    def __init__(self, *moves: Direction):
        self._moves = list(moves)
        self._index = 0

    def choose_direction(self, state):
        move = self._moves[self._index % len(self._moves)]
        self._index += 1
        return move


class SnakeGameSetupTest(unittest.TestCase):
    def test_both_snakes_start_three_cells_long_facing_each_other(self):
        game = _game()

        self.assertEqual(game.bodies["A"], [(1, 2), (1, 1), (1, 0)])
        self.assertEqual(game.bodies["B"], [(13, 12), (13, 13), (13, 14)])

    def test_board_starts_with_five_distinct_digits(self):
        # Five *values*, not five cells: v6 puts each one on the board
        # three to five times.
        self.assertEqual(len(set(_game().food.values())), FOOD_ON_BOARD)

    def test_each_of_them_is_there_in_three_to_five_copies(self):
        counts = Counter(_game().food.values())

        self.assertTrue(all(MIN_COPIES <= n <= MAX_COPIES for n in counts.values()), counts)

    def test_every_piece_of_food_is_a_digit_one_to_nine(self):
        self.assertTrue(all(1 <= digit <= 9 for digit in _game().food.values()))

    def test_food_never_spawns_on_top_of_a_snake(self):
        game = _game()

        self.assertFalse(set(game.food) & game.occupied)

    def test_rendered_board_matches_the_servers_format(self):
        rows = _game().render().splitlines()

        self.assertEqual(len(rows), 15)
        self.assertTrue(all(row.startswith("|") and row.endswith("|") for row in rows))
        self.assertTrue(all(len(row) == 17 for row in rows))
        self.assertIn("aaA", rows[1])
        self.assertIn("Bbb", rows[13])

    def test_a_non_square_board_renders_at_its_own_shape(self):
        rows = _game(rows=12, cols=20).render().splitlines()

        self.assertEqual(len(rows), 12)
        self.assertTrue(all(len(row) == 22 for row in rows))

    def test_state_for_reports_the_side_and_both_scores(self):
        game = _game()
        game.scores["A"] = 7

        state = game.state_for("B")

        self.assertEqual(state.side, "B")
        self.assertEqual(state.score_1, 7)
        self.assertEqual(state.remaining_moves, TOTAL_MOVES)


class BoardSizeTest(unittest.TestCase):
    """Each dimension is dealt per match, independently, and need not be
    square -- see the module docstring in training/arena.py."""

    def test_an_undealt_game_draws_both_dimensions_in_range(self):
        for seed in range(50):
            game = SnakeGame(rng=random.Random(seed))

            self.assertGreaterEqual(min(game.rows, game.cols), MIN_SIDE)
            self.assertLessEqual(max(game.rows, game.cols), MAX_SIDE)

    def test_the_dealt_boards_are_not_all_square(self):
        shapes = {(SnakeGame(rng=random.Random(s)).rows,
                   SnakeGame(rng=random.Random(s)).cols) for s in range(50)}

        self.assertTrue(any(rows != cols for rows, cols in shapes))

    def test_board_size_is_reported_the_way_the_server_states_it(self):
        self.assertEqual(_game(rows=15, cols=18).board_size, "15x18")

    def test_the_turn_state_carries_the_dealt_shape_through(self):
        board = _game(rows=12, cols=20).state_for("A").board

        self.assertEqual((board.height, board.width), (12, 20))

    def test_b_starts_facing_a_from_the_opposite_corner(self):
        game = _game(rows=12, cols=20)

        self.assertEqual(game.bodies["A"], [(1, 2), (1, 1), (1, 0)])
        self.assertEqual(game.bodies["B"], [(10, 17), (10, 18), (10, 19)])

    def test_food_stays_inside_a_non_square_board(self):
        game = _game(seed=7, rows=12, cols=20)

        for row, col in game.food:
            self.assertTrue(0 <= row < 12 and 0 <= col < 20)


class SnakeGameMoveTest(unittest.TestCase):
    def test_a_plain_move_shifts_the_body_and_pays_a_point(self):
        game = _game()
        game.food = {}

        game.apply("A", Direction.DOWN)

        self.assertEqual(game.bodies["A"], [(2, 2), (1, 2), (1, 1)])
        self.assertEqual(game.scores["A"], 1)
        self.assertIsNone(game.dead)

    def test_eating_the_wanted_digit_grows_us_and_pays_the_digit(self):
        game = _game()
        game.food = {(2, 2): 3}
        game.wanted = 3

        game.apply("A", Direction.DOWN)

        self.assertEqual(game.length("A"), 4)
        self.assertEqual(game.scores["A"], 300)

    def test_eating_the_wanted_digit_moves_the_shared_cycle_on(self):
        game = _game()
        game.food = {(2, 2): 3}
        game.wanted = 3

        game.apply("A", Direction.DOWN)

        # One cycle, not two: B is now after the 4 as well.
        self.assertEqual(game.wanted, 4)

    def test_nine_wraps_back_round_to_one(self):
        game = _game()
        game.food = {(2, 2): 9}
        game.wanted = 9

        game.apply("A", Direction.DOWN)

        self.assertEqual(game.scores["A"], 900)
        self.assertEqual(game.wanted, 1)

    def test_eating_the_wrong_digit_costs_five_hundred(self):
        game = _game()
        game.food = {(2, 2): 7}
        game.wanted = 2

        game.apply("A", Direction.DOWN)

        self.assertEqual(game.scores["A"], -500)
        self.assertEqual(game.length("A"), 4)  # swallowed all the same

    def test_the_run_slides_on_and_the_board_still_holds_five(self):
        # The digit five places ahead of the new start turns up, so the
        # board is always five consecutive values -- as every logged
        # frame is.
        game = _game()
        start = game.wanted

        game.apply("A", _towards(game, next(c for c, d in game.food.items() if d == start)))

        self.assertEqual(len(set(game.food.values())), FOOD_ON_BOARD)
        self.assertEqual(window_start(set(game.food.values())), following(start))

    def test_eating_the_target_clears_every_copy_of_it(self):
        # v6: only one copy of each digit is ever worth points, so the
        # rest go with it rather than sitting there as -500 traps.
        game = _game()
        start = game.wanted

        game.apply("A", _towards(game, next(c for c, d in game.food.items() if d == start)))

        self.assertNotIn(start, set(game.food.values()))

    def test_a_wrong_digit_is_put_back_rather_than_consumed(self):
        # The piece isn't cleared: the same value reappears elsewhere and
        # the run is left exactly as it was.
        game = _game()
        game.food = {(2, 2): 7}
        game.wanted = 2

        game.apply("A", Direction.DOWN)

        self.assertEqual(sorted(game.food.values()), [7])
        self.assertNotIn((2, 2), game.food)
        self.assertEqual(game.wanted, 2)

    def test_walking_off_the_board_crashes_without_ending_the_game(self):
        game = _game()

        game.apply("A", Direction.UP)  # row 1 -> row 0
        game.apply("A", Direction.UP)  # row 0 -> off the top edge

        self.assertIsNone(game.dead)
        self.assertEqual(game.crashes["A"], 1)

    def test_the_edge_that_crashes_follows_the_dealt_width(self):
        # A narrow board's right-hand wall arrives sooner than a wide
        # one's -- nothing here may assume 15 columns.
        game = _game(rows=12, cols=12)
        game.food = {}

        for _ in range(12):
            game.apply("A", Direction.RIGHT)

        self.assertGreater(game.crashes["A"], 0)

    def test_walking_into_a_body_crashes(self):
        game = _game()

        game.apply("A", Direction.LEFT)  # straight back into our own neck

        self.assertEqual(game.crashes["A"], 1)
        self.assertIsNone(game.dead)

    def test_walking_into_the_opponent_crashes(self):
        game = _game()
        game.bodies["B"] = [(2, 2), (2, 3), (2, 4)]

        game.apply("A", Direction.DOWN)

        self.assertEqual(game.crashes["A"], 1)

    def test_a_crash_leaves_the_snake_exactly_where_it_was(self):
        game = _game()
        before = list(game.bodies["A"])

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.bodies["A"], before)

    def test_the_first_crash_wipes_the_score_and_the_next_costs_five_hundred(self):
        game = _game()
        game.scores["A"] = 1200

        game.apply("A", Direction.LEFT)
        self.assertEqual(game.scores["A"], 0)

        game.scores["A"] = 400
        game.apply("A", Direction.LEFT)
        self.assertEqual(game.scores["A"], -100)

    def test_crashing_on_a_score_of_zero_still_costs_the_five_hundred(self):
        # Crashing is never a way to clear a debt, and it still spends
        # the one-off.
        game = _game()
        game.scores["A"] = 0

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.scores["A"], -500)
        self.assertEqual(game.crashes["A"], 1)

    def test_the_tail_past_three_cells_becomes_food_for_the_other_side(self):
        game = _game()
        game.bodies["A"] = [(5, c) for c in range(5, -1, -1)]  # six cells
        game.tail_food.clear()

        game.apply("A", Direction.LEFT)  # back into its own neck

        self.assertEqual(len(game.bodies["A"]), 3)
        self.assertEqual(len(game.tail_food), 3)
        self.assertEqual(set(game.tail_food.values()), {"B"})

    def test_a_three_cell_snake_has_no_tail_to_lose(self):
        game = _game()

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.tail_food, {})

    def test_the_opponent_eats_the_shed_tail_for_a_hundred_and_grows(self):
        game = _game(rows=12, cols=12)
        game.food = {}
        game.bodies["B"] = [(5, 5), (5, 6), (5, 7)]
        game.tail_food = {(5, 4): "B"}
        game.multipliers["B"] = 3
        game.scores["B"] = 0

        game.apply("B", Direction.LEFT)

        self.assertEqual(game.scores["B"], 300)
        self.assertEqual(len(game.bodies["B"]), 4)
        self.assertEqual(game.tail_food, {})

    def test_the_snake_that_shed_it_only_wipes_it(self):
        game = _game(rows=12, cols=12)
        game.food = {}
        game.bodies["A"] = [(5, 5), (5, 6), (5, 7)]
        game.tail_food = {(5, 4): "B"}  # A shed this, so only B may eat it
        game.scores["A"] = 0

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.scores["A"], TURN_POINTS)
        self.assertEqual(len(game.bodies["A"]), 3)
        self.assertEqual(game.tail_food, {})

    def test_falling_past_the_floor_ends_the_match(self):
        game = _game()
        game.scores["A"] = -2100
        game.crashes["A"] = 1  # so the next one is a flat 500

        game.apply("A", Direction.LEFT)

        self.assertEqual(game.scores["A"], -2600)
        self.assertEqual(game.dead, "A")


class PlayTest(unittest.TestCase):
    def test_a_full_game_runs_the_whole_move_budget(self):
        # Both snakes circle a 2x2 loop forever, so neither can crash
        # into anything. `play` deals bombs, and a loop may well sit
        # inside a blast zone -- which is why this checks that the budget
        # ran out and nobody was lost, and no longer that it tied.
        loop = (Direction.DOWN, Direction.RIGHT, Direction.UP, Direction.LEFT)
        result = play({"A": _Fixed(*loop), "B": _Fixed(*loop)}, seed=3)

        self.assertIsNone(result.dead)
        self.assertGreaterEqual(result.scores["A"], 0)

    def test_crashing_over_and_over_eventually_ends_it_at_the_floor(self):
        # Every move walks into its own neck. v7 pays nothing to the other
        # side for it, so B's score is just its own turns; A's falls 500 a
        # crash (after the first, which has nothing to wipe) until it
        # passes `game.crash.LOSS_FLOOR`.
        suicide = _Fixed(Direction.LEFT)
        loop = (Direction.DOWN, Direction.RIGHT, Direction.UP, Direction.LEFT)

        result = play({"A": suicide, "B": _Fixed(*loop)}, seed=1)

        self.assertEqual(result.dead, "A")
        self.assertEqual(result.winner, "B")
        self.assertLess(result.scores["A"], LOSS_FLOOR)
        self.assertGreater(result.scores["B"], 0)

    def test_food_is_reported_as_growth_over_the_starting_length(self):
        loop = (Direction.DOWN, Direction.RIGHT, Direction.UP, Direction.LEFT)
        result = play({"A": _Fixed(*loop), "B": _Fixed(*loop)}, seed=3)

        self.assertEqual(result.food["A"], 0)


class MatchResultTest(unittest.TestCase):
    def test_ties_count_as_half_a_win(self):
        result = MatchResult(games=4, wins=1, losses=1, ties=2)

        self.assertEqual(result.win_rate, 0.5)

    def test_margin_is_the_average_points_gap(self):
        result = MatchResult(games=2, score=300, opponent_score=100)

        self.assertEqual(result.margin, 100)

    def test_an_empty_match_reports_zeroes_rather_than_dividing_by_zero(self):
        result = MatchResult()

        self.assertEqual(result.win_rate, 0.0)
        self.assertEqual(result.margin, 0.0)

    def test_str_summarises_the_run(self):
        summary = str(MatchResult(games=2, wins=2, food=4, opponent_food=2, score=10))

        self.assertIn("2W-0L-0T", summary)
        self.assertIn("food 2.0 vs 1.0", summary)


class RunMatchTest(unittest.TestCase):
    def test_sides_are_swapped_every_other_game(self):
        seen = []

        class Watcher(Strategy):
            def choose_direction(self, state):
                seen.append(state.side)
                return Direction.LEFT  # kills whoever moves first, ending the game

        run_match(Watcher, Watcher, games=2, seed=5)

        self.assertEqual(seen[0], "A")

    def test_totals_add_up_across_the_run(self):
        loop = (Direction.DOWN, Direction.RIGHT, Direction.UP, Direction.LEFT)
        result = run_match(lambda: _Fixed(*loop), lambda: _Fixed(*loop), games=2, seed=3)

        self.assertEqual(result.games, 2)
        self.assertEqual(result.wins + result.losses + result.ties, 2)


class MainTest(unittest.TestCase):
    def test_prints_a_summary_of_the_requested_match(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["greedy", "trap", "--games", "2", "--seed", "1"])

        self.assertIn("greedy vs trap", output.getvalue())


class GameResultTest(unittest.TestCase):
    def test_is_immutable_so_a_finished_game_cannot_be_edited(self):
        result = GameResult(winner="A", scores={}, food={}, pickups={}, dead=None)

        with self.assertRaises(Exception):
            result.winner = "B"


class WallTest(unittest.TestCase):
    """The `#`, as the server plays it -- see game/walls.py."""

    def test_a_board_starts_with_one_wall(self):
        self.assertTrue(_game().walls)

    def test_the_wall_is_a_straight_odd_run_within_the_limit(self):
        from game.walls import MAX_WALL, is_vertical

        for seed in range(30):
            walls = _game(seed).walls
            self.assertTrue(1 <= len(walls) <= MAX_WALL, walls)
            self.assertEqual(len(walls) % 2, 1, walls)
            axis = 0 if is_vertical(walls) else 1
            spread = {cell[axis] for cell in walls}
            self.assertEqual(len(spread), len(walls), walls)  # contiguous, one per step

    def test_a_wall_never_shares_a_cell_with_anything_else(self):
        for seed in range(30):
            game = _game(seed)
            self.assertFalse(game.walls & set(game.food))
            self.assertFalse(game.walls & game.pickups)
            self.assertFalse(game.walls & game.occupied)

    def test_butting_it_costs_five_hundred_and_the_snake_stays_put(self):
        from game.walls import WALL_PENALTY

        game = _game()
        game.bodies["A"] = [(5, 5), (5, 4)]
        game.walls = {(4, 5)}
        before = list(game.bodies["A"])

        game.apply("A", Direction.UP)

        self.assertEqual(game.scores["A"], WALL_PENALTY)
        self.assertEqual(game.bodies["A"], before)
        self.assertIsNone(game.dead)

    def test_butting_it_is_not_a_death(self):
        game = _game()
        game.bodies["A"] = [(5, 5), (5, 4)]
        game.walls = {(4, 5)}

        game.apply("A", Direction.UP)

        self.assertIsNone(game.dead)

    def test_it_shrinks_once_a_round_not_once_a_move(self):
        game = _game()
        game.walls = {(6, 4), (6, 5), (6, 6)}

        game.apply("A", Direction.DOWN)
        self.assertEqual(len(game.walls), 3)  # A has moved, B has not

        game.apply("B", Direction.UP)
        self.assertEqual(len(game.walls), 1)  # the round is over

    def test_a_spent_wall_is_replaced(self):
        game = _game()
        game.walls = {(6, 5)}

        game.apply("A", Direction.DOWN)
        game.apply("B", Direction.UP)

        self.assertTrue(game.walls)
        self.assertNotEqual(game.walls, {(6, 5)})

    def test_the_board_draws_it_as_hash(self):
        game = _game()
        row, col = next(iter(game.walls))

        self.assertEqual(game.render().splitlines()[row][col + 1], "#")


class MultiplierTest(unittest.TestCase):
    """The pickups, as the server plays them."""

    def test_the_board_starts_with_two_pickups(self):
        from training.arena import PICKUPS_ON_BOARD

        self.assertEqual(len(_game().pickups), PICKUPS_ON_BOARD)

    def test_both_sides_start_at_one(self):
        self.assertEqual(_game().multipliers, {"A": 1, "B": 1})

    def test_a_pickup_never_shares_a_cell_with_food_or_a_snake(self):
        game = _game()

        self.assertFalse(game.pickups & set(game.food))
        self.assertFalse(game.pickups & game.occupied)

    def test_taking_one_pays_fifty_steps_the_multiplier_and_is_replaced(self):
        from training.arena import MULTIPLIER_POINTS, PICKUPS_ON_BOARD

        game = _game()
        cell = next(iter(game.pickups))
        direction = _towards(game, cell)

        game.apply("A", direction)

        self.assertEqual(game.scores["A"], MULTIPLIER_POINTS)
        self.assertEqual(game.multipliers["A"], 2)
        self.assertEqual(len(game.pickups), PICKUPS_ON_BOARD)
        self.assertNotIn(cell, game.pickups)

    def test_taking_one_does_not_grow_the_snake(self):
        game = _game()
        direction = _towards(game, next(iter(game.pickups)))  # this lays the body out
        before = game.length("A")

        game.apply("A", direction)

        self.assertEqual(game.length("A"), before)

    def test_a_digit_pays_its_face_value_times_that_snakes_multiplier(self):
        game = _game()
        game.multipliers["A"] = 3
        digit = game.wanted
        cell = next(c for c, value in game.food.items() if value == digit)

        game.apply("A", _towards(game, cell))

        self.assertEqual(game.scores["A"], digit * 100 * 3)

    def test_the_multiplier_is_per_side(self):
        game = _game()
        game.apply("A", _towards(game, next(iter(game.pickups))))

        self.assertEqual(game.multipliers["B"], 1)

    def test_the_payload_states_both_multipliers(self):
        game = _game()
        game.multipliers["A"], game.multipliers["B"] = 3, 5

        state = game.state_for("B")

        self.assertEqual((state.multiplier, state.their_multiplier), (5, 3))

    def test_the_board_draws_pickups_as_X(self):
        game = _game()
        row, col = next(iter(game.pickups))

        self.assertEqual(game.render().splitlines()[row][col + 1], "X")


class CamperTest(unittest.TestCase):
    """The logged opponent's habit, kept as an arena strategy -- see
    training/camper.py."""

    def test_the_camper_is_an_arena_strategy(self):
        from training.arena import STRATEGIES
        from training.camper import CamperStrategy

        self.assertIs(STRATEGIES["camper"], CamperStrategy)

    def test_the_dawdler_is_an_arena_strategy_that_does_bite_eventually(self):
        from training.arena import STRATEGIES
        from training.camper import DAWDLER_PATIENCE, make_dawdler

        self.assertIs(STRATEGIES["dawdler"], make_dawdler)
        # B circles a 2x3 block in its corner and stays out of the way.
        # Stars off: the dawdler does not know what one is, and placing
        # them draws from the same rng that lays out the digits, which
        # moves the board under a fixture that counts on reaching one.
        game = _game(seed=3)
        game.stars.clear()
        game._star_due = 10**9
        dawdler = make_dawdler()
        circling = _Fixed(Direction.LEFT, Direction.LEFT, Direction.UP,
                          Direction.RIGHT, Direction.RIGHT, Direction.DOWN)
        for _ in range(140):
            game.apply("A", dawdler.choose_direction(game.state_for("A")))
            if game.dead:
                break
            game.apply("B", circling.choose_direction(game.state_for("B")))
            if game.dead:
                break

        self.assertGreater(DAWDLER_PATIENCE, 0)
        self.assertIsNone(game.dead)
        self.assertGreater(game.length("A"), 3)

    def test_the_hoverer_is_an_arena_strategy_that_keeps_its_distance(self):
        from training.arena import STRATEGIES
        from training.camper import HOVERER_DISTANCE, make_hoverer

        self.assertIs(STRATEGIES["hoverer"], make_hoverer)
        self.assertGreater(HOVERER_DISTANCE, 2)

    def test_the_camper_never_bites_the_digit_it_is_beside(self):
        from training.camper import CamperStrategy

        game = _game(seed=3)
        camper = CamperStrategy()
        for _ in range(120):
            game.apply("A", camper.choose_direction(game.state_for("A")))
            if game.dead:
                break
            game.apply("B", Direction.LEFT if game.bodies["B"][0][1] > 1 else Direction.UP)
            if game.dead:
                break

        self.assertEqual(game.length("A"), 3)


if __name__ == "__main__":
    unittest.main()

import random
import unittest
from contextlib import redirect_stdout
from io import StringIO

from bot.strategy import Play
from game.board import WALL_MARKER
from game.cube import CubeDirection, chebyshev
from training.cube_arena import STRATEGIES, CubeGame, _opponents, _plate_cells, main, run_cube_match, run_split


def deal(seed=1, **size) -> CubeGame:
    return CubeGame(rng=random.Random(seed), **size)


def bare(**size) -> CubeGame:
    """A game with nothing on the board but the snakes."""
    game = deal(**size)
    for things in (game.food, game.pickups, game.walls, game.bombs):
        things.clear()
    game._plate = None
    return game


class DealTest(unittest.TestCase):
    def test_the_v11_quantities(self):
        game = deal()
        copies = [list(game.food.values()).count(digit) for digit in range(1, 6)]
        self.assertTrue(all(10 <= count <= 15 for count in copies), copies)
        self.assertEqual(len(game.pickups), 6)
        self.assertEqual(sorted(game.bombs.values()).count("💣"), 6)
        self.assertEqual(len(game.bombs), 21)

    def test_nothing_edible_is_near_a_bomb(self):
        game = deal()
        self.assertFalse((set(game.food) | game.pickups) & game._blast_zone())

    def test_both_start_on_level_ten(self):
        self.assertEqual(deal().bodies["A"][0], (10, 1, 2))
        self.assertEqual(deal().bodies["B"][0], (10, 18, 17))

    def test_each_side_is_shown_its_own_planes(self):
        game = deal()
        state = game.state_for("B")
        self.assertEqual(state.cube.head, game.bodies["B"][0])
        drawn = game._drawn()
        self.assertTrue(all(drawn.get(cell, " ") == marker for cell, marker in state.cube.cells.items()))


class PlayTest(unittest.TestCase):
    def test_climbing_moves_the_snake_a_level_up(self):
        game = bare()
        game.play("A", Play(CubeDirection.ASCEND))
        self.assertEqual(game.bodies["A"][0], (9, 1, 2))
        self.assertEqual(game.crashes["A"], 0)

    def test_leaving_through_the_top_is_a_crash(self):
        game = bare()
        game.bodies["A"] = [(0, 5, 5), (0, 5, 4), (0, 5, 3)]
        game.play("A", Play(CubeDirection.ASCEND))
        self.assertEqual(game.crashes["A"], 1)

    def test_a_shot_goes_through_levels_until_a_wall(self):
        game = bare()
        game.scores["A"] = 6000
        game.bodies["B"] = [(2, 1, 3), (2, 1, 2), (2, 1, 1)]
        self.assertEqual(game._shot_at("A", CubeDirection.ASCEND), (2, 1, 2))
        game.play("A", Play(CubeDirection.ASCEND, shoot=True))
        self.assertEqual(game.bodies["B"], [(2, 1, 3)])
        game.walls = {(5, 1, 2)}
        self.assertIsNone(game._shot_at("A", CubeDirection.ASCEND))

    def test_a_bomb_goes_off_from_the_level_below(self):
        game = bare()
        game.scores["A"] = 900
        game.bombs = {(7, 1, 2): "💣"}
        game.play("A", Play(CubeDirection.ASCEND))
        self.assertEqual(game.scores["A"], 0)
        self.assertGreater(min(chebyshev(cell, (9, 1, 2)) for cell in game.bombs), 2)

    def test_a_plate_loses_a_ring_a_round_and_goes(self):
        game = bare()
        game._plate = (0, (4, 10, 10), 1)
        game.walls = _plate_cells(game._plate)
        self.assertEqual(len(game.walls), 9)
        game._shrink_wall()
        self.assertEqual(game.walls, {(4, 10, 10)})
        game._shrink_wall()
        self.assertEqual(game.walls, set())
        game._shrink_wall()
        self.assertEqual(game.walls, set())

    def test_a_star_is_fair_and_both_can_see_it(self):
        game = bare()
        self.assertTrue(game._place_star())
        (star,) = game.stars
        for side in "AB":
            self.assertEqual(game.state_for(side).cube.cells[star], "⭐")
        game.stars.clear()
        self.assertTrue(game._place_star(anywhere=True))

    def test_walls_are_drawn(self):
        game = bare()
        game.walls = {(10, 5, 5)}
        self.assertEqual(game.state_for("A").cube.cells[(10, 5, 5)], WALL_MARKER)

    def test_splitting_a_match_does_not_change_it(self):
        whole = run_cube_match("flat", "flat", 3, seed=5)
        self.assertEqual(run_split("flat", "flat", 3, seed=5), whole)

    def test_all_means_everyone_else(self):
        self.assertEqual(set(_opponents("cube", "all")), set(STRATEGIES) - {"cube"})
        self.assertEqual(_opponents("cube", "flat"), ["flat"])

    def test_a_whole_game_from_the_command_line(self):
        output = StringIO()
        with redirect_stdout(output):
            main(["cube", "flat", "--games", "1"])
        self.assertIn("cube vs flat: 100.0%", output.getvalue())


if __name__ == "__main__":
    unittest.main()

import random
import unittest

from game.board import Board
from game.montecarlo import Outcome, approximate_body_order, simulate_rollout
from game.direction import Direction


class ApproximateBodyOrderTest(unittest.TestCase):
    def test_reconstructs_a_straight_line_head_first(self):
        occupied = frozenset({(2, 2), (1, 2), (0, 2)})
        order = approximate_body_order((2, 2), occupied)
        self.assertEqual(order, [(2, 2), (1, 2), (0, 2)])

    def test_reconstructs_an_l_shape(self):
        occupied = frozenset({(14, 11), (13, 11), (13, 12)})
        order = approximate_body_order((14, 11), occupied)
        self.assertEqual(order[0], (14, 11))
        self.assertEqual(set(order), occupied)
        # each consecutive pair must be orthogonally adjacent
        for a, b in zip(order, order[1:]):
            self.assertEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)

    def test_appends_disconnected_cells_without_dropping_them(self):
        # (5, 5) isn't adjacent to anything reachable from the head -- an
        # artificial case that can't happen for a real snake body, but the
        # reconstruction shouldn't silently lose a cell over it.
        occupied = frozenset({(0, 0), (0, 1), (5, 5)})
        order = approximate_body_order((0, 0), occupied)
        self.assertEqual(set(order), occupied)
        self.assertIn((5, 5), order)


class SimulateRolloutTest(unittest.TestCase):
    def test_loses_on_an_immediate_wall_collision(self):
        board = Board.parse("|...|")
        outcome = simulate_rollout(
            board, [(0, 0)], None, frozenset(), Direction.LEFT, max_depth=20, rng=random.Random(0)
        )
        self.assertEqual(outcome, Outcome.LOSS)

    def test_wins_when_the_opponent_has_no_legal_move(self):
        board = Board.parse("|.....|\n|.....|\n|.....|\n|.....|\n|.....|")
        # Opponent's head at (0,0) is boxed in: up/left are the board edge,
        # right/down are blocked by our body. The wall cells (0,1)/(1,0)
        # are placed mid-list (not last) so they aren't treated as our own
        # retracting tail this round.
        my_body = [(2, 2), (0, 1), (1, 0), (2, 1)]
        opp_body = [(0, 0)]
        outcome = simulate_rollout(
            board, my_body, opp_body, frozenset(), Direction.RIGHT, max_depth=20, rng=random.Random(1)
        )
        self.assertEqual(outcome, Outcome.WIN)

    def test_survives_the_full_horizon_alone_in_open_space(self):
        board = Board.parse("|.....|\n|.....|\n|.....|\n|.....|\n|.....|")
        outcome = simulate_rollout(
            board, [(2, 2)], None, frozenset(), Direction.UP, max_depth=10, rng=random.Random(2)
        )
        self.assertEqual(outcome, Outcome.SURVIVED)

    def test_head_on_collision_is_a_draw(self):
        # Two length-1 snakes, one cell apart, forced to move directly at
        # each other with no other legal option for either.
        board = Board.parse("|...|")
        my_body = [(0, 0)]
        opp_body = [(0, 2)]
        outcome = simulate_rollout(
            board, my_body, opp_body, frozenset(), Direction.RIGHT, max_depth=5, rng=random.Random(3)
        )
        self.assertEqual(outcome, Outcome.DRAW)


if __name__ == "__main__":
    unittest.main()

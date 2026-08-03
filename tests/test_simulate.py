import unittest

from game.board import Board
from game.simulate import deepest_survivable


class DeepestSurvivableTest(unittest.TestCase):
    def test_open_board_survives_the_full_requested_depth(self):
        board = Board.parse("|.....|\n|.....|\n|.....|\n|.....|\n|.....|")
        self.assertEqual(deepest_survivable(board, (2, 2), blocked=frozenset(), depth=5), 5)

    def test_capped_at_the_requested_depth_even_with_more_room(self):
        board = Board.parse("|.....|\n|.....|\n|.....|\n|.....|\n|.....|")
        self.assertEqual(deepest_survivable(board, (2, 2), blocked=frozenset(), depth=3), 3)

    def test_immediate_dead_end_survives_zero_further_moves(self):
        # A single free cell walled in on both sides of a 1-row board.
        board = Board.parse("|a.a|")
        self.assertEqual(
            deepest_survivable(board, (0, 1), blocked=frozenset({(0, 0), (0, 2)}), depth=5), 0
        )

    def test_stops_exactly_at_the_end_of_a_short_corridor(self):
        # Two more free cells (col 1, col 2) before a wall at col 3; a wall
        # at col 0 (the position we're simulating from) blocks doubling back.
        board = Board.parse("|a...a|")
        result = deepest_survivable(board, (0, 1), blocked=frozenset({(0, 0), (0, 4)}), depth=8)
        self.assertEqual(result, 2)

    def test_cannot_double_back_through_its_own_starting_cell(self):
        # Regression: earlier version let the search oscillate back onto
        # `head` itself (as if it were still empty), inflating survival in
        # a short corridor. `head` must count as occupied from the start.
        board = Board.parse("|a..a|")
        # Free cells are (0,1) and (0,2) only; starting at (0,1), the only
        # real progress is one step right to (0,2), then stuck.
        result = deepest_survivable(board, (0, 1), blocked=frozenset({(0, 0), (0, 3)}), depth=5)
        self.assertEqual(result, 1)

    def test_depth_zero_returns_zero_without_recursing(self):
        board = Board.parse("|.....|")
        self.assertEqual(deepest_survivable(board, (0, 2), blocked=frozenset(), depth=0), 0)

    def test_out_of_bounds_head_returns_zero(self):
        board = Board.parse("|...|")
        self.assertEqual(deepest_survivable(board, (5, 5), blocked=frozenset(), depth=5), 0)


if __name__ == "__main__":
    unittest.main()

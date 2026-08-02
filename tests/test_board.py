import unittest

from game.board import Board


class BoardTest(unittest.TestCase):
    def test_parses_rows(self):
        board = Board.parse("..*\n...\n...")
        self.assertEqual(board.height, 3)
        self.assertEqual(board.width, 3)

    def test_finds_food(self):
        board = Board.parse("..*\n...\n.*.")
        self.assertEqual(sorted(board.food_positions()), [(0, 2), (2, 1)])

    def test_empty_board(self):
        board = Board.parse("")
        self.assertEqual(board.height, 0)
        self.assertEqual(board.width, 0)
        self.assertEqual(board.food_positions(), [])

    def test_strips_pipe_border_from_real_server_rows(self):
        # Rows as actually sent by the server: wrapped in `|...|`.
        board = Board.parse("|..*|\n|...|\n|.*.|")
        self.assertEqual(board.height, 3)
        self.assertEqual(board.width, 3)
        self.assertEqual(sorted(board.food_positions()), [(0, 2), (2, 1)])

    def test_in_bounds(self):
        board = Board.parse("|...|\n|...|")
        self.assertTrue(board.in_bounds(0, 0))
        self.assertTrue(board.in_bounds(1, 2))
        self.assertFalse(board.in_bounds(2, 0))
        self.assertFalse(board.in_bounds(0, 3))
        self.assertFalse(board.in_bounds(-1, 0))

    def test_at(self):
        board = Board.parse("|.A*|")
        self.assertEqual(board.at(0, 1), "A")

    def test_reachable_area_on_open_board(self):
        board = Board.parse("|...|\n|...|\n|...|")
        self.assertEqual(board.reachable_area((1, 1), blocked=frozenset()), 9)

    def test_reachable_area_stops_at_blocked_cells(self):
        # A 1x3 pocket sealed off from the rest of the board by 'x' walls.
        board = Board.parse("|xxxx.|\n|.....|")
        blocked = frozenset({(0, 0), (0, 1), (0, 2), (0, 3)})
        self.assertEqual(board.reachable_area((0, 4), blocked=blocked), 6)

    def test_reachable_area_of_a_sealed_start_cell_is_zero(self):
        board = Board.parse("|...|")
        self.assertEqual(board.reachable_area((0, 1), blocked=frozenset({(0, 1)})), 0)

    def test_reachable_area_out_of_bounds_start_is_zero(self):
        board = Board.parse("|...|")
        self.assertEqual(board.reachable_area((5, 5), blocked=frozenset()), 0)

    def test_distances_from_on_open_board(self):
        board = Board.parse("|...|\n|...|\n|...|")
        distances = board.distances_from((1, 1), blocked=frozenset())
        self.assertEqual(distances[(1, 1)], 0)
        self.assertEqual(distances[(0, 1)], 1)
        self.assertEqual(distances[(0, 0)], 2)

    def test_distances_from_stops_at_blocked_cells(self):
        board = Board.parse("|x.|\n|..|")
        distances = board.distances_from((1, 0), blocked=frozenset({(0, 0)}))
        self.assertNotIn((0, 0), distances)
        self.assertEqual(distances[(1, 1)], 1)
        self.assertEqual(distances[(0, 1)], 2)

    def test_distances_from_start_that_is_itself_blocked(self):
        # A snake's own head is a member of its own occupied-cells set --
        # distance to itself must still be 0, `blocked` only stops movement
        # *into* a cell, not being the start.
        board = Board.parse("|...|")
        distances = board.distances_from((0, 1), blocked=frozenset({(0, 1)}))
        self.assertEqual(distances[(0, 1)], 0)
        self.assertEqual(distances[(0, 0)], 1)
        self.assertEqual(distances[(0, 2)], 1)

    def test_distances_from_out_of_bounds_start_is_empty(self):
        board = Board.parse("|...|")
        self.assertEqual(board.distances_from((5, 5), blocked=frozenset()), {})


if __name__ == "__main__":
    unittest.main()

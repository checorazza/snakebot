import unittest

from game.board import Board, parse_size


class BoardTest(unittest.TestCase):
    def test_parses_rows(self):
        board = Board.parse("..1\n...\n...")
        self.assertEqual(board.height, 3)
        self.assertEqual(board.width, 3)

    def test_finds_food(self):
        board = Board.parse("..1\n...\n.1.")
        self.assertEqual(sorted(board.food_positions()), [(0, 2), (2, 1)])

    def test_empty_board(self):
        board = Board.parse("")
        self.assertEqual(board.height, 0)
        self.assertEqual(board.width, 0)
        self.assertEqual(board.food_positions(), [])

    def test_strips_pipe_border_from_real_server_rows(self):
        # Rows as actually sent by the server: wrapped in `|...|`.
        board = Board.parse("|..1|\n|...|\n|.1.|")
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
        board = Board.parse("|.A1|")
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


class ParseSizeTest(unittest.TestCase):
    def test_reads_the_servers_rows_by_columns(self):
        self.assertEqual(parse_size("15x18"), (15, 18))

    def test_tolerates_spacing_and_capitals(self):
        self.assertEqual(parse_size(" 12 X 20 "), (12, 20))

    def test_missing_or_unreadable_sizes_are_simply_absent(self):
        for text in (None, "", "square", "15", "15x18x3", "axb", "0x5", "5x0", "-3x4"):
            self.assertIsNone(parse_size(text), text)


class DeclaredSizeTest(unittest.TestCase):
    """The board need not be square, and a row whose trailing empty cells
    were trimmed would otherwise shrink the board -- see game/board.py."""

    def test_a_non_square_board_keeps_its_own_shape(self):
        board = Board.parse("|aaA  |\n|  1  |\n|Bbb  |")

        self.assertEqual((board.height, board.width), (3, 5))

    def test_trimmed_rows_are_padded_back_to_the_declared_width(self):
        board = Board.parse("|aaA|\n|  1|\n|Bbb|", size=(3, 6))

        self.assertEqual((board.height, board.width), (3, 6))
        self.assertEqual(board.rows, ["aaA   ", "  1   ", "Bbb   "])
        self.assertEqual(board.at(0, 5), " ")

    def test_missing_rows_are_filled_in_as_empty(self):
        board = Board.parse("|aaA|", size=(3, 3))

        self.assertEqual(board.rows, ["aaA", "   ", "   "])

    def test_extra_rows_and_columns_are_trimmed_to_the_declared_shape(self):
        board = Board.parse("|aaAxx|\n|.....|\n|#####|", size=(2, 3))

        self.assertEqual(board.rows, ["aaA", "..."])

    def test_without_a_declared_size_the_string_speaks_for_itself(self):
        board = Board.parse("|aaA|\n|  1|", size=None)

        self.assertEqual((board.height, board.width), (2, 3))


class MultiplierPickupTest(unittest.TestCase):
    """`X` marks a multiplier pickup. It is not food and not a snake."""

    def test_finds_every_pickup(self):
        board = Board.parse("|X 1 X|\n|  A  |")

        self.assertEqual(sorted(board.multiplier_positions()), [(0, 0), (0, 4)])

    def test_a_pickup_is_not_counted_as_food(self):
        board = Board.parse("|X 1 X|\n|  A  |")

        self.assertEqual(board.food_digits(), {(0, 2): 1})

    def test_a_board_without_pickups_has_none(self):
        self.assertEqual(Board.parse("|  1  |").multiplier_positions(), [])


class WallTest(unittest.TestCase):
    """`#` marks the wall. It is not food, not a pickup, not a snake."""

    BOARD = "\n".join(["|# 1 X|", "|#  A |", "|#   B|"])

    def test_finds_every_wall_cell(self):
        board = Board.parse(self.BOARD)

        self.assertEqual(sorted(board.wall_positions()), [(0, 0), (1, 0), (2, 0)])

    def test_a_wall_is_not_food_and_not_a_pickup(self):
        board = Board.parse(self.BOARD)

        self.assertEqual(board.food_digits(), {(0, 2): 1})
        self.assertEqual(board.multiplier_positions(), [(0, 4)])

    def test_a_board_without_a_wall_has_none(self):
        self.assertEqual(Board.parse("|  1  |").wall_positions(), [])


class TerminalCellsTest(unittest.TestCase):
    """A terminal cell is reached but never passed through -- what a digit
    we may not eat is to the search (see game/search.py)."""

    def test_a_terminal_cell_gets_a_distance_but_nothing_beyond_it_does(self):
        board = Board.parse("|A7   |")

        distances = board.distances_from((0, 0), frozenset(), terminal=frozenset({(0, 1)}))

        self.assertEqual(distances, {(0, 0): 0, (0, 1): 1})

    def test_cells_reachable_another_way_are_still_reached(self):
        board = Board.parse("|A7 |\n|   |")

        distances = board.distances_from((0, 0), frozenset(), terminal=frozenset({(0, 1)}))

        self.assertEqual(distances[(0, 2)], 4)  # round through the second row, not through the 7

    def test_without_terminal_cells_nothing_changes(self):
        board = Board.parse("|A7   |")

        self.assertEqual(len(board.distances_from((0, 0), frozenset())), 5)


if __name__ == "__main__":
    unittest.main()

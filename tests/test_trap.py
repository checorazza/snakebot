import unittest

from game.board import Board
from game.trap import is_trap


class IsTrapTest(unittest.TestCase):
    def test_open_board_is_not_a_trap(self):
        board = Board.parse("|...|\n|...|\n|...|")
        self.assertFalse(is_trap(board, (1, 1), blocked=frozenset()))

    def test_fully_enclosed_pocket_is_a_trap_even_if_roomy(self):
        # A 2x2 room (4 cells) walled off on all four sides from a much
        # bigger board -- big enough to fit a body of length 4, but with
        # no exit at all.
        board = Board.parse(
            "\n".join(
                [
                    "|  a   |",
                    "|      |",
                    "|aa    |",
                    "|      |",
                ]
            )
        )
        # Room is (0,0),(0,1),(1,0),(1,1); (0,2) and (2,0)/(2,1) wall two
        # sides, (1,2) -- e.g. a snake's own head sitting there -- walls
        # the last one.
        blocked = frozenset({(0, 2), (2, 0), (2, 1), (1, 2)})
        self.assertTrue(is_trap(board, (1, 1), blocked=blocked))

    def test_pocket_connected_to_the_rest_of_the_board_is_not_a_trap(self):
        # Same room, but (1, 2) is left open this time -- the room still
        # connects to the rest of the board through it.
        board = Board.parse(
            "\n".join(
                [
                    "|  a   |",
                    "|      |",
                    "|aa    |",
                    "|      |",
                ]
            )
        )
        blocked = frozenset({(0, 2), (2, 0), (2, 1)})
        self.assertFalse(is_trap(board, (1, 1), blocked=blocked))

    def test_out_of_bounds_or_blocked_start_counts_as_trapped(self):
        board = Board.parse("|...|")
        self.assertTrue(is_trap(board, (5, 5), blocked=frozenset()))
        self.assertTrue(is_trap(board, (0, 1), blocked=frozenset({(0, 1)})))


if __name__ == "__main__":
    unittest.main()

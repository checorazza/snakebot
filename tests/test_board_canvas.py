"""The canvas is Tkinter, but the decision of what colour a cell is is
not -- `_cell_color` is a pure function and is where the bugs live.

This file exists because of one: the `X` pickups of v4 had no case at
all, so they fell through to the background colour and a pickup was
drawn as an empty cell. The bot was chasing them and the window showed
it walking to nothing.
"""
import unittest

from game.board import Board
from game.snake import opponent_snake, own_snake
from gui.board_canvas import (
    COLOR_BACKGROUND,
    COLOR_FOOD,
    COLOR_PICKUP,
    LEGACY_FOOD,
    _cell_color,
)

ROWS = ["aaA  1  X", "    *   B"]


def _colors(rows: list[str] = ROWS, side: str = "A") -> dict[str, str]:
    """Every distinct character on the board, mapped to the colour it
    would be drawn in."""
    board = Board.parse("\n".join("|" + row + "|" for row in rows))
    me, them = own_snake(board, side), opponent_snake(board, side)
    return {
        board.at(row, col): _cell_color(board.at(row, col), (row, col), me, them)
        for row in range(board.height)
        for col in range(board.width)
    }


class CellColorTest(unittest.TestCase):
    def test_a_pickup_is_drawn_and_is_not_the_background(self):
        self.assertEqual(_colors()["X"], COLOR_PICKUP)
        self.assertNotEqual(COLOR_PICKUP, COLOR_BACKGROUND)

    def test_a_pickup_does_not_look_like_food(self):
        # Eating a pickup is always right; four digits in five cost 500.
        # They must not be the same colour.
        self.assertNotEqual(COLOR_PICKUP, COLOR_FOOD)

    def test_a_digit_is_still_food(self):
        self.assertEqual(_colors()["1"], COLOR_FOOD)

    def test_unnumbered_food_from_the_old_logs_still_draws(self):
        self.assertEqual(_colors()[LEGACY_FOOD], COLOR_FOOD)

    def test_an_empty_cell_is_the_background(self):
        self.assertEqual(_colors()[" "], COLOR_BACKGROUND)

    def test_snakes_are_neither(self):
        colors = _colors()
        for cell in ("A", "a", "B"):
            self.assertNotIn(colors[cell], (COLOR_BACKGROUND, COLOR_FOOD, COLOR_PICKUP))


if __name__ == "__main__":
    unittest.main()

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
    COLOR_WALL,
    LEGACY_FOOD,
    _cell_color,
    _glyph_color,
)

ROWS = ["aaA  1  X", "  # *   B"]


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


class WallTest(unittest.TestCase):
    """The `#` was invisible when the rule shipped: `_cell_color` had no
    case for it, so a wall drew as bare floor and the bot appeared to
    swerve around nothing. This file already existed because the `X`
    pickups did exactly the same thing a rule earlier."""

    def test_a_wall_is_drawn_and_is_not_the_background(self):
        self.assertEqual(_colors()["#"], COLOR_WALL)
        self.assertNotEqual(COLOR_WALL, COLOR_BACKGROUND)

    def test_a_wall_looks_like_neither_food_nor_a_pickup(self):
        # It is the one thing on the board worth no points at all.
        self.assertNotIn(COLOR_WALL, (COLOR_FOOD, COLOR_PICKUP))

    def test_a_wall_carries_its_own_character(self):
        self.assertIsNotNone(_glyph_color("#"))

    def test_bare_floor_carries_no_character(self):
        self.assertIsNone(_glyph_color(" "))

    def test_every_marker_on_the_board_is_visible(self):
        # The regression test for the whole class of bug: nothing that is
        # not empty space may share the background colour.
        colors = _colors()
        for cell, color in colors.items():
            if cell != " ":
                self.assertNotEqual(color, COLOR_BACKGROUND, f"{cell!r} is invisible")


if __name__ == "__main__":
    unittest.main()

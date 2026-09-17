"""Renders a `Board` onto a Tkinter canvas.

Pure rendering: takes a `Board` + which `side` is "ours" and draws it.
Knows nothing about where the data came from (live play or a log replay).
"""
from __future__ import annotations

import tkinter as tk

from game.board import FOOD_MARKERS, MULTIPLIER_MARKER, Board
from game.snake import opponent_snake, own_snake

CELL_SIZE = 24

COLOR_BACKGROUND = "#1e1e1e"
COLOR_GRID = "#333333"
COLOR_FOOD = "#f5c518"
COLOR_FOOD_TEXT = "#1e1e1e"
LEGACY_FOOD = "*"  # unnumbered food, so old logs still replay
# A multiplier pickup is not food and must not look like it: eating one
# is always right, while four of the five digits cost 500.
COLOR_PICKUP = "#8e24aa"
COLOR_PICKUP_TEXT = "#ffffff"
COLOR_OWN_HEAD = "#43a047"
COLOR_OWN_BODY = "#a5d6a7"
COLOR_OPPONENT_HEAD = "#e53935"
COLOR_OPPONENT_BODY = "#ef9a9a"


class BoardCanvas:
    def __init__(self, parent: tk.Widget, cell_size: int = CELL_SIZE):
        self._cell_size = cell_size
        self.widget = tk.Canvas(parent, background=COLOR_BACKGROUND, highlightthickness=0)
        self.widget.pack(fill="both", expand=True)

    def draw(self, board: Board, side: str) -> None:
        canvas = self.widget
        canvas.delete("all")

        size = self._cell_size
        canvas.config(width=max(board.width, 1) * size, height=max(board.height, 1) * size)

        me = own_snake(board, side) if side else None
        opponent = opponent_snake(board, side) if side else None

        for row in range(board.height):
            for col in range(board.width):
                self._draw_cell(canvas, board, row, col, me, opponent)

    def _draw_cell(self, canvas, board: Board, row: int, col: int, me, opponent) -> None:
        size = self._cell_size
        x0, y0 = col * size, row * size
        x1, y1 = x0 + size, y0 + size
        cell = board.at(row, col)
        color = _cell_color(cell, (row, col), me, opponent)
        canvas.create_rectangle(x0, y0, x1, y1, fill=color, outline=COLOR_GRID)
        if cell in FOOD_MARKERS or cell == MULTIPLIER_MARKER:
            # The digit is the whole point of a piece now -- which one it
            # is decides whether eating it pays or costs 500 -- and an `X`
            # has to be readable as an `X` and not as some other digit.
            canvas.create_text(
                (x0 + x1) / 2, (y0 + y1) / 2, text=cell,
                fill=COLOR_PICKUP_TEXT if cell == MULTIPLIER_MARKER else COLOR_FOOD_TEXT,
                font=("TkDefaultFont", max(size // 2, 6), "bold"),
            )


def _cell_color(cell: str, pos: tuple[int, int], me, opponent) -> str:
    prize = _prize_color(cell)
    if prize:
        return prize
    if _occupies(me, pos):
        return _snake_color(pos, me, COLOR_OWN_HEAD, COLOR_OWN_BODY)
    if _occupies(opponent, pos):
        return _snake_color(pos, opponent, COLOR_OPPONENT_HEAD, COLOR_OPPONENT_BODY)
    return COLOR_BACKGROUND


def _prize_color(cell: str) -> str | None:
    """The colour of something worth eating, or None if the cell isn't
    one. The two kinds are deliberately different colours: a pickup is
    always worth taking, while four digits in five cost 500."""
    if cell == MULTIPLIER_MARKER:
        return COLOR_PICKUP
    if cell in FOOD_MARKERS or cell == LEGACY_FOOD:
        return COLOR_FOOD
    return None


def _occupies(snake, pos: tuple[int, int]) -> bool:
    return snake is not None and pos in snake.occupied


def _snake_color(pos: tuple[int, int], snake, head_color: str, body_color: str) -> str:
    return head_color if pos == snake.head else body_color

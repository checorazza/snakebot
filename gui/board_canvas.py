"""Renders a `Board` onto a Tkinter canvas.

Pure rendering: takes a `Board` + which `side` is "ours" and draws it.
Knows nothing about where the data came from (live play or a log replay).
"""
from __future__ import annotations

import tkinter as tk

from game.board import Board
from game.snake import opponent_snake, own_snake

CELL_SIZE = 24

COLOR_BACKGROUND = "#1e1e1e"
COLOR_GRID = "#333333"
COLOR_FOOD = "#f5c518"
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
        own_cells = me.occupied if me else frozenset()
        opponent_cells = opponent.occupied if opponent else frozenset()

        for row in range(board.height):
            for col in range(board.width):
                cell = board.at(row, col)
                x0, y0 = col * size, row * size
                x1, y1 = x0 + size, y0 + size

                if cell == "*":
                    color = COLOR_FOOD
                elif (row, col) in own_cells:
                    color = COLOR_OWN_HEAD if (row, col) == me.head else COLOR_OWN_BODY
                elif (row, col) in opponent_cells:
                    color = COLOR_OPPONENT_HEAD if (row, col) == opponent.head else COLOR_OPPONENT_BODY
                else:
                    color = COLOR_BACKGROUND

                canvas.create_rectangle(x0, y0, x1, y1, fill=color, outline=COLOR_GRID)

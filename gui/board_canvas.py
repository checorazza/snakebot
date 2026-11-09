"""Renders a `Board` onto a Tkinter canvas.

Pure rendering: takes a `Board` + which `side` is "ours" and draws it.
Knows nothing about where the data came from (live play or a log replay).
"""
from __future__ import annotations

import tkinter as tk

from game.board import (
    FOOD_MARKERS,
    MULTIPLIER_MARKER,
    STAR_MARKER,
    TAIL_FOOD,
    WALL_MARKER,
    Board,
)
from game.bombs import BOMB_MARKERS, blast_zone
from game.cube import is_cube, planes
from game.snake import Snake, markers, opponent_snake, own_snake

CELL_SIZE = 24
CUBE_CELL_SIZE = 16  # three 20x20 planes have to fit side by side
LABEL_HEIGHT = 22
PLANE_LABELS = {
    "board_x": "x: our column, from the side",
    "board_y": "y: our row, from the front",
    "board_z": "z: our level, from above",
}
COLOR_LABEL = "#cfd8dc"

COLOR_BACKGROUND = "#1e1e1e"
COLOR_GRID = "#333333"
COLOR_FOOD = "#f5c518"
COLOR_FOOD_TEXT = "#1e1e1e"
LEGACY_FOOD = "*"  # unnumbered food, so old logs still replay
# A multiplier pickup is not food and must not look like it: eating one
# is always right, while four of the five digits cost 500.
COLOR_PICKUP = "#8e24aa"
COLOR_PICKUP_TEXT = "#ffffff"
# The `#` wall: an obstacle, not a prize and not a snake, so it gets a
# colour that reads as neither. It is drawn solid because that is what it
# is to a snake -- a cell that cannot be entered -- even though it is
# temporary and will shrink away from its ends (see game/walls.py).
# Shed tail (v7). One colour per side rather than one for "tail food",
# because which letter is in the circle is the whole of the rule: it says
# who may eat it, and that is never the snake that dropped it.
# Bombs, and the ground they cover. The zone is shaded rather than
# outlined because that is the thing worth seeing: a bot steering round
# an empty-looking cell is only legible once the cell is not empty-looking.
COLOR_STAR = "#fdd835"
COLOR_STAR_TEXT = "#4e342e"
COLOR_BOMB = "#b71c1c"
COLOR_BOMB_TEXT = "#ffffff"
COLOR_BLAST = "#3a2326"
COLOR_TAIL_FOOD_A = "#26a69a"
COLOR_TAIL_FOOD_B = "#ef6c00"
COLOR_TAIL_FOOD_TEXT = "#ffffff"
COLOR_WALL = "#78909c"
COLOR_WALL_TEXT = "#263238"
COLOR_OWN_HEAD = "#43a047"
COLOR_OWN_BODY = "#a5d6a7"
COLOR_OPPONENT_HEAD = "#e53935"
COLOR_OPPONENT_BODY = "#ef9a9a"


class BoardCanvas:
    def __init__(self, parent: tk.Widget, cell_size: int = CELL_SIZE):
        self._cell_size = cell_size
        self._size = cell_size
        self.widget = tk.Canvas(parent, background=COLOR_BACKGROUND, highlightthickness=0)
        self.widget.pack(fill="both", expand=True)

    def draw(self, board: Board, side: str, turn: dict | None = None) -> None:
        """Render the board. `turn` is the `your_turn` payload, which is
        where the invincibility counters live -- without them an
        inverted snake's head is drawn on the wrong cell, because the
        case alone no longer says which is which (`game.snake`)."""
        self.widget.delete("all")
        if turn and is_cube(turn):
            self._draw_cube(side, turn)
            return
        self._size = self._cell_size
        self._resize(max(board.width, 1), max(board.height, 1))
        self._draw_board(board, side, turn)

    def _resize(self, columns: int, lines: int, extra: int = 0) -> None:
        self.widget.config(width=columns * self._size, height=lines * self._size + extra)

    def _draw_cube(self, side: str, turn: dict) -> None:
        """The three planes of a v11 turn side by side, each under its
        name. They are three views of one position, not three boards."""
        self._size = CUBE_CELL_SIZE
        drawings = planes(turn)
        width = sum(plane.width for plane in drawings.values()) + len(drawings) - 1
        self._resize(width, max(plane.height for plane in drawings.values()), LABEL_HEIGHT)
        left = 0
        for name, plane in drawings.items():
            self.widget.create_text(
                left * self._size, LABEL_HEIGHT / 2, text=PLANE_LABELS[name], fill=COLOR_LABEL, anchor="w"
            )
            self._draw_board(plane, side, turn, left=left, top=LABEL_HEIGHT)
            left += plane.width + 1

    def _draw_board(self, board: Board, side: str, turn: dict | None, left: int = 0, top: int = 0) -> None:
        canvas = self.widget
        mine, theirs = _invincibility(turn, side)
        me = own_snake(board, side, mine) if side else None
        opponent = _opponent(board, side, theirs) if side else None

        # The ground a bomb covers, so that a bot steering round an
        # apparently empty cell reads as deliberate rather than broken.
        blast = blast_zone(board.bombs())

        for row in range(board.height):
            for col in range(board.width):
                self._draw_cell(canvas, board, row, col, me, opponent, blast, (left, top))

    def _draw_cell(
        self, canvas, board: Board, row: int, col: int, me, opponent, blast=frozenset(), origin=(0, 0)
    ) -> None:
        size = self._size
        x0, y0 = (origin[0] + col) * size, origin[1] + row * size
        x1, y1 = x0 + size, y0 + size
        cell = board.at(row, col)
        color = _cell_color(cell, (row, col), me, opponent, blast)
        canvas.create_rectangle(x0, y0, x1, y1, fill=color, outline=COLOR_GRID)
        glyph = _glyph_color(cell)
        if glyph:
            # The digit is the whole point of a piece now -- which one it
            # is decides whether eating it pays or costs 500 -- and an `X`
            # or a `#` has to be readable as itself, not as some digit.
            canvas.create_text(
                (x0 + x1) / 2, (y0 + y1) / 2, text=cell, fill=glyph,
                font=("TkDefaultFont", max(size // 2, 6), "bold"),
            )


def _opponent(board: Board, side: str, invincible: bool) -> Snake | None:
    """The rival as this drawing shows it. A plane of the cube can cut
    through their body and miss the head, and it still has to be drawn."""
    whole = opponent_snake(board, side, invincible)
    if whole is not None:
        return whole
    body = markers("B" if side == "A" else "A", invincible)[1]
    return Snake(head=(-1, -1), occupied=set(board.find_all(body)))


def _invincibility(turn: dict | None, side: str) -> tuple[bool, bool]:
    """(ours, theirs) as booleans, read from a `your_turn` payload. Both
    False without one, which is what every log before v10 looks like."""
    keys = ("invincible_1", "invincible_2")
    if side != "A":
        keys = keys[::-1]
    return tuple(_turns(turn, key) > 0 for key in keys)


def _turns(turn: dict | None, key: str) -> int:
    """One counter from a `your_turn` payload, 0 when it has none."""
    value = (turn or {}).get(key, 0)
    return value if isinstance(value, int) else 0


def _cell_color(cell: str, pos: tuple[int, int], me, opponent, blast=frozenset()) -> str:
    prize = _prize_color(cell)
    if prize:
        return prize
    if _occupies(me, pos):
        return _snake_color(pos, me, COLOR_OWN_HEAD, COLOR_OWN_BODY)
    if _occupies(opponent, pos):
        return _snake_color(pos, opponent, COLOR_OPPONENT_HEAD, COLOR_OPPONENT_BODY)
    if pos in blast:
        return COLOR_BLAST
    return COLOR_BACKGROUND


_PRIZE_COLORS = {
    WALL_MARKER: COLOR_WALL,
    MULTIPLIER_MARKER: COLOR_PICKUP,
    TAIL_FOOD["A"]: COLOR_TAIL_FOOD_A,
    TAIL_FOOD["B"]: COLOR_TAIL_FOOD_B,
    **{marker: COLOR_BOMB for marker in BOMB_MARKERS},
    STAR_MARKER: COLOR_STAR,
}


def _prize_color(cell: str) -> str | None:
    """The colour of whatever is sitting on the cell, or None for bare
    floor. Three kinds, three deliberately different colours: a pickup is
    always worth taking, four digits in five cost 500, and the wall is
    not worth anything at all -- it is the one that costs 500 and takes
    the move with it."""
    if cell in FOOD_MARKERS or cell == LEGACY_FOOD:
        return COLOR_FOOD
    return _PRIZE_COLORS.get(cell)


_GLYPH_COLORS = {
    WALL_MARKER: COLOR_WALL_TEXT,
    MULTIPLIER_MARKER: COLOR_PICKUP_TEXT,
    TAIL_FOOD["A"]: COLOR_TAIL_FOOD_TEXT,
    TAIL_FOOD["B"]: COLOR_TAIL_FOOD_TEXT,
    **{marker: COLOR_BOMB_TEXT for marker in BOMB_MARKERS},
    STAR_MARKER: COLOR_STAR_TEXT,
}


def _glyph_color(cell: str) -> str | None:
    """The colour to write the cell's own character in, or None when there
    is nothing to write."""
    if cell in FOOD_MARKERS:
        return COLOR_FOOD_TEXT
    return _GLYPH_COLORS.get(cell)


def _occupies(snake, pos: tuple[int, int]) -> bool:
    return snake is not None and pos in snake.occupied


def _snake_color(pos: tuple[int, int], snake, head_color: str, body_color: str) -> str:
    return head_color if pos == snake.head else body_color

"""The v11 board (4 Nov 2026): a cube, seen three slices at a time.

A cell is `(level, row, col)` and level 0 is the top. The server never
sends the whole cube -- only the three planes through our own head:

* `board_z`, our level from above: rows by cols, the classic board.
* `board_y`, our row from the front: levels by cols.
* `board_x`, our column from the side: levels by rows.

This module turns those three drawings into one mapping from cell to
marker, and nothing else. What was seen on earlier turns is
`game.cube_memory`'s business.

The flat rules keep their own `game.direction.Direction`. Two more
members there would have made every `for direction in Direction` in the
flat search walk off a board that has no levels.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Tuple

from game.board import Board
from game.bombs import REACH

Cell = Tuple[int, int, int]

PLANES = ("board_x", "board_y", "board_z")


class CubeDirection(str, Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    ASCEND = "ascend"
    DESCEND = "descend"

    @property
    def delta(self) -> Cell:
        """(level, row, col) offset of one step this way."""
        return _DELTAS[self]


_DELTAS = {
    CubeDirection.UP: (0, -1, 0),
    CubeDirection.DOWN: (0, 1, 0),
    CubeDirection.LEFT: (0, 0, -1),
    CubeDirection.RIGHT: (0, 0, 1),
    CubeDirection.ASCEND: (-1, 0, 0),
    CubeDirection.DESCEND: (1, 0, 0),
}


def step(cell: Cell, direction: CubeDirection) -> Cell:
    d_level, d_row, d_col = direction.delta
    return cell[0] + d_level, cell[1] + d_row, cell[2] + d_col


def in_bounds(cell: Cell, size: Cell) -> bool:
    return all(0 <= place < side for place, side in zip(cell, size))


def manhattan(a: Cell, b: Cell) -> int:
    """How many moves apart two cells are with nothing in the way."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def chebyshev(a: Cell, b: Cell) -> int:
    """How far apart two cells are for a bomb: diagonals count as one."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def around(cell: Cell, reach: int) -> Iterator[Cell]:
    """The cube of cells within `reach` of `cell`, itself included. Not
    clipped to the board."""
    span = range(-reach, reach + 1)
    level, row, col = cell
    return ((level + i, row + j, col + k) for i in span for j in span for k in span)


def blast_zone(bombs: dict[Cell, str]) -> set[Cell]:
    """Every cell where a head would set one of `bombs` off: 5x5x5 round a
    big one, 3x3x3 round a small one."""
    return {near for cell, marker in bombs.items() for near in around(cell, REACH[marker])}


@dataclass(frozen=True)
class CubeView:
    """What one turn shows of the cube."""

    size: Cell
    head: Cell
    cells: dict[Cell, str]  # every visible cell, empty ones included


def is_cube(data: dict) -> bool:
    """Whether a payload describes a v11 board."""
    return "levels" in data and all(isinstance(data.get(name), str) for name in PLANES)


def view_from_event_data(data: dict) -> CubeView | None:
    """The visible part of the cube, or None for a flat payload -- or for a
    `game_over`, which has no head to hang the planes on."""
    head = _head(data)
    if head is None or not is_cube(data):
        return None
    size = (data["levels"], data["rows"], data["cols"])
    cells: dict[Cell, str] = {}
    for name in PLANES:
        cells.update(_placed(name, planes(data)[name], head))
    return CubeView(size=size, head=head, cells=cells)


def planes(data: dict) -> dict[str, Board]:
    """The three drawings as flat boards, padded to their declared size."""
    levels, rows, cols = data["levels"], data["rows"], data["cols"]
    sizes = {"board_x": (levels, rows), "board_y": (levels, cols), "board_z": (rows, cols)}
    return {name: Board.parse(data[name], size) for name, size in sizes.items()}


def _head(data: dict) -> Cell | None:
    head = data.get("head")
    if not isinstance(head, dict):
        return None
    return head["level"], head["row"], head["col"]


def _placed(name: str, plane: Board, head: Cell) -> dict[Cell, str]:
    """A plane's cells at their place in the cube."""
    place = _PLACES[name]
    return {
        place(line, char, head): marker
        for line, row in enumerate(plane.rows)
        for char, marker in enumerate(row)
    }


_PLACES = {
    "board_x": lambda line, char, head: (line, char, head[2]),
    "board_y": lambda line, char, head: (line, head[1], char),
    "board_z": lambda line, char, head: (head[0], line, char),
}

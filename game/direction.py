"""Movement directions for the Snake game."""
from __future__ import annotations

from enum import Enum


class Direction(str, Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"

    @property
    def opposite(self) -> "Direction":
        return _OPPOSITES[self]

    @property
    def delta(self) -> tuple[int, int]:
        """(row, col) offset applied by moving one step in this direction."""
        return _DELTAS[self]


_OPPOSITES = {
    Direction.UP: Direction.DOWN,
    Direction.DOWN: Direction.UP,
    Direction.LEFT: Direction.RIGHT,
    Direction.RIGHT: Direction.LEFT,
}

_DELTAS = {
    Direction.UP: (-1, 0),
    Direction.DOWN: (1, 0),
    Direction.LEFT: (0, -1),
    Direction.RIGHT: (0, 1),
}


def step(position: tuple[int, int], direction: Direction) -> tuple[int, int]:
    """Return the (row, col) reached by moving one step from `position`."""
    row, col = position
    d_row, d_col = direction.delta
    return row + d_row, col + d_col

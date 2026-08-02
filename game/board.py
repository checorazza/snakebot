"""Parsing for the `board` field sent in `your_turn` events.

Confirmed from real match logs: each row is wrapped in `|...|` border
characters and is `cols` characters wide inside them; there are `rows`
rows. Cells are `' '` (empty), `'*'` (food), or a snake marker -- 'A'/'B'
for a head, 'a'/'b' for body -- whichever letter belongs to a given side
is resolved in `game.snake`, not here.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

FOOD_MARKER = "*"


@dataclass
class Board:
    raw: str
    rows: list[str] = field(init=False)

    def __post_init__(self) -> None:
        self.rows = [self._strip_border(row) for row in self.raw.splitlines() if row]

    @staticmethod
    def _strip_border(row: str) -> str:
        if row.startswith("|") and row.endswith("|"):
            return row[1:-1]
        return row

    @property
    def height(self) -> int:
        return len(self.rows)

    @property
    def width(self) -> int:
        return len(self.rows[0]) if self.rows else 0

    def in_bounds(self, row: int, col: int) -> bool:
        return 0 <= row < self.height and 0 <= col < self.width

    def at(self, row: int, col: int) -> str:
        return self.rows[row][col]

    def find_all(self, *markers: str) -> list[tuple[int, int]]:
        """Return (row, col) coordinates of every cell matching any of `markers`."""
        marker_set = set(markers)
        return [
            (row_index, col_index)
            for row_index, row in enumerate(self.rows)
            for col_index, cell in enumerate(row)
            if cell in marker_set
        ]

    def food_positions(self) -> list[tuple[int, int]]:
        return self.find_all(FOOD_MARKER)

    def reachable_area(self, start: tuple[int, int], blocked: frozenset[tuple[int, int]]) -> int:
        """Count cells reachable from `start` by flood-fill, without crossing `blocked` cells or the edge.

        Used to spot dead ends before they're entered: a pocket smaller
        than the snake itself can't be safely coiled into.
        """
        if not self.in_bounds(*start) or start in blocked:
            return 0

        seen = {start}
        frontier = [start]
        while frontier:
            row, col = frontier.pop()
            for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                neighbor = (row + d_row, col + d_col)
                if neighbor in seen or neighbor in blocked or not self.in_bounds(*neighbor):
                    continue
                seen.add(neighbor)
                frontier.append(neighbor)
        return len(seen)

    def distances_from(
        self, start: tuple[int, int], blocked: frozenset[tuple[int, int]]
    ) -> dict[tuple[int, int], int]:
        """BFS shortest-step distance from `start` to every reachable cell.

        `start` is always distance 0 even if it's itself in `blocked` --
        e.g. computing distances from a snake's own current head, which is
        naturally a member of that snake's occupied-cells set. `blocked`
        only prevents moving *into* a cell, not being the start.
        """
        if not self.in_bounds(*start):
            return {}

        distances = {start: 0}
        frontier = deque([start])
        while frontier:
            row, col = frontier.popleft()
            for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                neighbor = (row + d_row, col + d_col)
                if neighbor in distances or neighbor in blocked or not self.in_bounds(*neighbor):
                    continue
                distances[neighbor] = distances[(row, col)] + 1
                frontier.append(neighbor)
        return distances

    @classmethod
    def parse(cls, raw: str) -> "Board":
        return cls(raw=raw)

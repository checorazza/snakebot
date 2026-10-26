"""Parsing for the `board` field sent in `your_turn` events.

Confirmed from real match logs: each row is wrapped in `|...|` border
characters and is `cols` characters wide inside them; there are `rows`
rows. Cells are `' '` (empty), a digit `'1'`-`'9'` (food), an `'X'`
(a multiplier pickup), or a snake marker -- 'A'/'B' for a head, 'a'/'b'
for body -- whichever letter belongs to a given side is resolved in
`game.snake`, not here.

Food used to be an unnumbered `'*'`. It is numbered now, and the number
is the whole of that rule: only one digit is edible at any moment (see
`game.sequence`), the rest cost 500 points to touch. So a food cell's
*value* matters as much as its position, and `food_digits` rather than
`food_positions` is what the search actually wants.

Two `'X'` pickups sit on the board alongside the food. They are not food:
taking one pays a flat 50, does not grow the snake, and raises the
eater's score multiplier by a step for the rest of the match. They are
never a hazard, so nothing here or in `game.safety` needs to avoid one --
see `game.sequence` for what they are worth, which is a great deal more
than the 50.

A single `'#'` wall also sits on the board: a straight run of cells, odd
in length and at most 11 long. It is the one obstacle here that is
neither a snake nor worth points, and it behaves like nothing else in the
game -- walking into it costs 500 and *leaves the snake where it is*
rather than killing it. So a wall cell can never be occupied (which is
what `blocked` means everywhere in this package) and yet stepping at one
is not a death. `game.walls` holds the rest, including the fact that it
shrinks from both ends and is therefore a temporary obstacle.

The size is **not** fixed: every match is dealt a board with each side
drawn between 12 and 20, and it needn't be square. Nothing here assumes
otherwise -- `height` and `width` are read off the string, and every
caller works in those terms rather than in constants.

The server also states the size outright, as `board_size: "15x18"` (rows
by columns). Passing it to `parse` is worth the trouble: an empty cell is
a space, so a row whose trailing empties get trimmed anywhere along the
way would silently make the board narrower than it is, and every
coordinate past the trim point would be wrong or raise. Given the
declared size, rows are padded back out to it.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

FOOD_MARKERS = "123456789"
MULTIPLIER_MARKER = "X"
WALL_MARKER = "#"

# Tail food (v7, 7 Oct 2026), keyed by the side that may eat it -- which
# is what the letter in the circle means, and it is the *other* snake's
# crash that puts it there. A crashes, A's tail becomes `TAIL_FOOD["B"]`.
#
# Written as escapes rather than as the characters themselves so this file
# reads the same whatever encoding it is opened with. They are one code
# point each, inside the BMP, so indexing a row by position still works.
TAIL_FOOD = {"A": "Ⓐ", "B": "Ⓑ"}  # circled A / circled B
TAIL_FOOD_MARKERS = tuple(TAIL_FOOD.values())

# Proximity bombs (v8, 14 Oct 2026). Unlike every other marker these are
# outside the Basic Multilingual Plane -- two UTF-16 units each, three
# UTF-8 bytes -- which breaks column arithmetic in languages that index
# strings by unit. Python indexes by code point, so `rows[r][c]` keeps
# working and nothing here needs to care; `game.bombs` has the rule.
BOMB_MARKERS = ("💣", "🧨")  # big, small

# Shot food (v9, 21 Oct 2026): what is left of a snake that was shot.
# The old unnumbered `*` marker, back in a new job -- which is why old
# logs still render: it was food then and it is food now. Unlike the
# shed tail it carries no letter, because **either** snake may eat it.
SHOT_FOOD_MARKER = "*"

# The star (v10, 28 Oct 2026). U+2B50, inside the BMP like the circled
# letters, and sent bare -- no U+FE0F variation selector -- so it is
# always exactly one character and one column.
STAR_MARKER = "⭐"


_OTHER_SIDE = {"A": "B", "B": "A"}


@dataclass
class Board:
    raw: str
    size: tuple[int, int] | None = None  # (rows, cols) as the server declared them
    rows: list[str] = field(init=False)

    def __post_init__(self) -> None:
        stripped = [self._strip_border(row) for row in self.raw.splitlines() if row]
        self.rows = _sized(stripped, self.size)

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
        return self.find_all(*FOOD_MARKERS)

    def multiplier_positions(self) -> list[tuple[int, int]]:
        """Every cell holding a multiplier pickup. Two, in every board the
        server has dealt since the rule came in."""
        return self.find_all(MULTIPLIER_MARKER)

    def wall_positions(self) -> list[tuple[int, int]]:
        """Every cell of the `#` wall. One straight run at a time, so these
        are collinear -- `game.walls` is what reads the shape."""
        return self.find_all(WALL_MARKER)

    def bombs(self) -> dict[tuple[int, int], str]:
        """Every bomb on the board, mapped to its marker -- which is what
        says how far it reaches (`game.bombs`).

        Nothing here is blocked: a head can walk onto a bomb's cell and
        into its blast zone. It simply should not, which is a question
        for `game.safety` and not for the board.
        """
        return {pos: self.at(*pos) for pos in self.find_all(*BOMB_MARKERS)}

    def star_positions(self) -> list[tuple[int, int]]:
        """Every `⭐` on the board.

        One at a time for most of the match, and ten at once in the last
        hundred moves (`game.star`). Always worth having: it feeds, it
        grows, and it buys fifty turns of not being punished for
        anything.
        """
        return self.find_all(STAR_MARKER)

    def shot_food_positions(self) -> list[tuple[int, int]]:
        """Every `*` on the board: the remains of a snake that was shot.

        No side to it -- whoever gets there eats it (`game.shooting`) --
        which is what separates it from the shed tail, and what makes it
        a race rather than a gift.
        """
        return self.find_all(SHOT_FOOD_MARKER)

    def tail_food_positions(self, side: str) -> list[tuple[int, int]]:
        """The shed-tail cells `side` is allowed to eat, which are the
        ones the *other* snake dropped by crashing (`game.crash`).

        Worth +100 times our multiplier and a cell of growth, in any order
        and with no sequence to respect -- the one food on the board that
        is not part of the digit cycle.
        """
        return self.find_all(TAIL_FOOD[side])

    def shed_tail_positions(self, side: str) -> list[tuple[int, int]]:
        """The cells `side` shed by crashing: its own tail, which only the
        opponent may eat. Stepping on one clears it for nothing, which is
        how a crash is denied to them."""
        return self.find_all(TAIL_FOOD[_OTHER_SIDE[side]])

    def food_digits(self) -> dict[tuple[int, int], int]:
        """Every food cell and the digit written on it."""
        return {pos: int(self.at(*pos)) for pos in self.food_positions()}

    def reachable_area(self, start: tuple[int, int], blocked: frozenset[tuple[int, int]]) -> int:
        """Count cells reachable from `start` by flood-fill, without crossing `blocked` cells or the edge.

        Used to spot dead ends before they're entered: a pocket smaller
        than the snake itself can't be safely coiled into.
        """
        if start in blocked:
            return 0
        return len(self._bfs_distances(start, blocked))

    def distances_from(
        self,
        start: tuple[int, int],
        blocked: frozenset[tuple[int, int]],
        terminal: frozenset[tuple[int, int]] = frozenset(),
    ) -> dict[tuple[int, int], int]:
        """BFS shortest-step distance from `start` to every reachable cell.

        `start` is always distance 0 even if it's itself in `blocked` --
        e.g. computing distances from a snake's own current head, which is
        naturally a member of that snake's occupied-cells set. `blocked`
        only prevents moving *into* a cell, not being the start.

        A `terminal` cell can be stepped onto but not through: it gets a
        distance, and nothing is reached by way of it. That is what a
        digit we may not eat is -- a 500-point fine to land on and no road
        to anywhere, while any other move is open (see `game.search`).
        """
        return self._bfs_distances(start, blocked, terminal)

    def _bfs_distances(
        self,
        start: tuple[int, int],
        blocked: frozenset[tuple[int, int]],
        terminal: frozenset[tuple[int, int]] = frozenset(),
    ) -> dict[tuple[int, int], int]:
        """Shared flood-fill core behind `reachable_area`/`distances_from`:
        BFS step-distances from `start` to every cell reachable without
        crossing `blocked` or the edge. `start` always gets distance 0,
        even if it's itself in `blocked` -- `reachable_area` checks for
        that case itself before calling this, since it needs the opposite.
        """
        if not self.in_bounds(*start):
            return {}

        distances = {start: 0}
        frontier = deque([start])
        while frontier:
            self._expand(frontier.popleft(), distances, frontier, blocked, terminal)
        return distances

    def _expand(
        self,
        cell: tuple[int, int],
        distances: dict[tuple[int, int], int],
        frontier: deque,
        blocked: frozenset[tuple[int, int]],
        terminal: frozenset[tuple[int, int]],
    ) -> None:
        """One BFS step: record every unseen, unblocked neighbour of `cell`
        and queue it -- unless it is terminal, which is reached but never
        expanded."""
        for neighbor in self._neighbors(*cell):
            if self._blocked_or_seen(neighbor, distances, blocked):
                continue
            distances[neighbor] = distances[cell] + 1
            if neighbor not in terminal:
                frontier.append(neighbor)

    @staticmethod
    def _neighbors(row: int, col: int) -> tuple[tuple[int, int], ...]:
        return ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))

    def _blocked_or_seen(
        self,
        cell: tuple[int, int],
        distances: dict[tuple[int, int], int],
        blocked: frozenset[tuple[int, int]],
    ) -> bool:
        return cell in distances or cell in blocked or not self.in_bounds(*cell)

    @classmethod
    def parse(cls, raw: str, size: tuple[int, int] | None = None) -> "Board":
        return cls(raw=raw, size=size)


def parse_size(text: str | None) -> tuple[int, int] | None:
    """The server's `board_size` field: "15x18" is 15 rows by 18 columns.

    `None` when it's absent or unreadable, which just means the board
    string is left to speak for its own dimensions.
    """
    parts = (text or "").lower().split("x")
    if len(parts) != 2:
        return None
    return _positive_dimensions(*parts)


def _positive_dimensions(rows: str, cols: str) -> tuple[int, int] | None:
    try:
        size = int(rows.strip()), int(cols.strip())
    except ValueError:
        return None
    return size if min(size) > 0 else None


def _sized(rows: list[str], size: tuple[int, int] | None) -> list[str]:
    """`rows` forced to exactly the declared shape, padding with the empty
    cell. Without a declared size the string is taken as it stands."""
    if size is None:
        return rows
    row_count, col_count = size
    shaped = [row.ljust(col_count)[:col_count] for row in rows[:row_count]]
    shaped.extend(" " * col_count for _ in range(row_count - len(shaped)))
    return shaped

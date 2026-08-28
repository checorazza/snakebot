"""Head-to-tail ordering of a snake's cells, and how honest that ordering is.

The board says which cells a snake occupies, never the order from head to
tail -- but the order is what says which cell the snake *releases* on its
next ordinary move, and therefore whether the gap it is about to squeeze
into is a gap at all.

`game.montecarlo.approximate_body_order` reconstructs the order by walking
outward from the head through adjacent occupied cells. Its docstring calls
that "normally exact... whenever the body really is a simple path -- which
it always is in practice", and the first half is true. The second half is
not: a snake's path never *overlaps* itself, but it very often runs
alongside itself, and two cells that touch on the board needn't be
consecutive along the snake. The walk then cuts the corner.

Checked against every logged match -- comparing the reconstructed tail to
the cell the snake actually vacated on its next move -- that walk names the
wrong tail in 19.3% of positions overall, and the rate climbs with length:

    body 5-9    12.3%      body 15-19   27.2%
    body 10-14  19.7%      body 20-24   33.6%
    body 25+    39.3%

which is precisely the situation the bot dies in. One logged loss
(`game_Cobra_vs_mibot_winner-Cobra_f91ba6b0`) is exactly
this: the walk released a cell adjacent to a one-cell pocket, so
`game.search` scored stepping into that pocket as opening onto 196 cells,
preferred it to a move with 194 genuinely free cells, and was dead two
turns later.

So this module walks the same way but *reports whether it had a choice*.
A step with exactly one unvisited neighbour is forced and therefore
correct; the first step with two or more is a guess, and from there the
ordering is not to be trusted. Callers that only need "which cells are
occupied" can ignore the flag; callers that want to release a tail must
not, and should hold the whole body in place instead -- which costs a
little pessimism about space and never invents any.
"""
from __future__ import annotations

from dataclasses import dataclass

Cell = tuple[int, int]


@dataclass(frozen=True)
class Body:
    """A snake's cells, head first.

    `ordered` says whether the order past the head was forced by the board
    or guessed at. When it's False the cells are all really there, but
    which one is the tail is unknown -- see `stepped`.
    """

    cells: tuple[Cell, ...]
    ordered: bool

    @property
    def head(self) -> Cell:
        return self.cells[0]

    def __len__(self) -> int:
        return len(self.cells)

    def __iter__(self):
        return iter(self.cells)

    def stepped(self, head: Cell, ate: bool) -> "Body":
        """This body one move later, with its head on `head`.

        The tail is released only when the move doesn't eat *and* we know
        which cell the tail is. Not knowing, we keep every cell: that
        makes the snake look one cell longer than it is for the rest of
        the lookahead, which understates the room available and never
        overstates it.
        """
        if ate or not self.ordered:
            return Body((head,) + self.cells, self.ordered)
        return Body((head,) + self.cells[:-1], True)


def order_body(head: Cell, occupied: frozenset[Cell]) -> Body:
    """Walk `occupied` from `head` towards the tail.

    `Body.ordered` is True only when every step of the walk had exactly
    one place left to go, which makes the whole ordering forced by the
    board rather than chosen by the walk.
    """
    cells = [head]
    visited = {head}
    while len(cells) < len(occupied):
        forced = _only_way_on(cells[-1], occupied, visited)
        if forced is None:
            cells.extend(cell for cell in occupied if cell not in visited)
            return Body(tuple(cells), ordered=False)
        visited.add(forced)
        cells.append(forced)
    return Body(tuple(cells), ordered=True)


def _only_way_on(cell: Cell, occupied: frozenset[Cell], visited: set[Cell]) -> Cell | None:
    """The single unvisited body cell touching `cell`, or None when the
    walk has a choice to make (or nowhere left to go) and the ordering
    from here on would be a guess."""
    candidates = [n for n in _neighbours(cell) if n in occupied and n not in visited]
    return candidates[0] if len(candidates) == 1 else None


def _neighbours(cell: Cell) -> tuple[Cell, ...]:
    row, col = cell
    return ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))

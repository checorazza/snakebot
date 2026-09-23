"""The `#` wall: what it costs, and how long each of its cells lasts.

The rule (v5, 23 Sep 2026) is short but none of it behaves like anything
else on the board:

* There is **one** wall at a time: a straight run, horizontal or
  vertical, of an odd length up to 11, dropped on empty cells.
* Walking your head into it costs `WALL_PENALTY` and **your snake does
  not move**. It is not a death and it does not end the game. So a wall
  is the only hazard here that can be bumped into and survived -- which
  makes it the move of last resort when every other one kills us, and
  `game.safety` treats it that way.
* After both players have moved the wall **shrinks toward its centre**,
  losing one cell at each end: 11 -> 9 -> 7 -> ... -> 1 -> gone. Then a
  new one appears somewhere else.

That last point is the one worth playing. A wall is not scenery, it is a
countdown: its outermost cells are free again next round, and the whole
thing is gone in `(length - 1) / 2` rounds. The lifetime needs no history
to work out -- a cell `d` steps from the centre of the run survives
exactly `d` more rounds, and `d` is read straight off the geometry. A
corridor that a wall seems to seal may be open by the time we reach it,
and a pocket it seems to make safe will not stay that way.

`remaining_rounds` is that calculation, and `passable_after` is the
question the search actually asks: will this cell be clear by the time I
could get there?
"""
from __future__ import annotations

Cell = tuple[int, int]

# Bumping into a wall: the same 500 a wrong digit costs, except the snake
# stays put and so loses the move as well.
WALL_PENALTY = -500

# The longest wall the server deals, and the step it shrinks by at each
# end per round. Lengths are always odd, so a wall always has a single
# centre cell and dies by reaching it.
MAX_WALL = 11
SHRINK_PER_ROUND = 1


def is_vertical(cells: frozenset[Cell] | set[Cell]) -> bool:
    """Whether the run lies in one column. A single cell counts as
    vertical; nothing downstream cares which way a 1-cell wall points."""
    return len({col for _, col in cells}) <= 1


def centre(cells: frozenset[Cell] | set[Cell]) -> Cell | None:
    """The middle cell of the run, which is the last one to disappear.

    Walls are odd-length, so the middle is a real cell rather than a gap
    between two. An empty board has no wall and no centre.
    """
    if not cells:
        return None
    ordered = sorted(cells)
    return ordered[len(ordered) // 2]


def remaining_rounds(cells: frozenset[Cell] | set[Cell], cell: Cell) -> int:
    """How many more rounds `cell` stays a wall.

    The wall shrinks from its ends *inward*, so it is the ends that go
    first and the centre that lasts longest -- a length-5 wall has its two
    tips clear after one round, the next pair after two, and the centre
    after three. A cell `d` from the centre of a run of length `L`
    therefore has `(L - 1) / 2 - d` rounds left. Zero means still solid
    for the move about to be made and clear from the round after.

    A cell that isn't part of the wall is already clear, so it gets 0.
    """
    middle = centre(cells)
    if middle is None or cell not in cells:
        return 0
    axis = 0 if is_vertical(cells) else 1
    from_centre = abs(cell[axis] - middle[axis])
    return (len(cells) - 1) // 2 - from_centre


def lifetimes(cells: frozenset[Cell] | set[Cell]) -> dict[Cell, int]:
    """Every wall cell mapped to the rounds it has left."""
    return {cell: remaining_rounds(cells, cell) for cell in cells}


def passable_after(cells: frozenset[Cell] | set[Cell], cell: Cell, rounds: int) -> bool:
    """Whether `cell` is clear for a snake arriving in `rounds` rounds.

    The comparison is `<` rather than `<=` because the shrink happens
    *after* both players have moved: a cell with one round left is still
    solid for the move we are about to make and clear for the one after.
    """
    return remaining_rounds(cells, cell) < rounds


def still_walled(cells: frozenset[Cell] | set[Cell], rounds: int) -> frozenset[Cell]:
    """The cells that are still wall after `rounds` rounds have passed."""
    return frozenset(
        cell for cell in cells if not passable_after(cells, cell, rounds)
    )


def shrunk(cells: frozenset[Cell] | set[Cell]) -> frozenset[Cell]:
    """The wall as it stands after one round: both end cells gone.

    Returns an empty set once the wall has shrunk past its centre, which
    is the server's cue to place a new one somewhere else.
    """
    return still_walled(cells, 1)

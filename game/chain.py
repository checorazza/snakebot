"""Planning a run of bites.

A wrong bite costs 500 but still advances the cycle -- whatever we
swallow, right or wrong, the next digit we are allowed to eat is that one
plus one. That single fact is what makes the numbered game playable at
all, because food only respawns when something is eaten: if the digit we
want is not on the board and we refuse to eat anything else, nothing
changes and nothing ever will. Measured on the arena, a bot that declines
every wrong bite finds the digit it wants on 4.5% of turns and spends the
other 95.5% deadlocked, eating 0.6 pieces a game.

So the board is a small planning problem. Pay 500 once to enter the cycle
at a digit that *is* present, and then every consecutive digit after it is
free money: eat an 8 when we wanted a 2 (-500), and the 9 beside it is now
the digit we want (+900). Chains of three or four links are better still,
and the entry fee is paid only on the first.

A chain is therefore a run of cells whose digits ascend by exactly one,
and its worth is what the bites pay, each discounted by how far off it is
-- `decay ** steps`, the same shape the single-target term used. Distance
to the first link is the real path (the caller's BFS); between links it is
Manhattan, which is what the old two-hop target selection used and is
close enough for ranking. Nothing is forced to eat, so a chain that would
lose points is simply not taken, and `best_chain` never returns one.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.sequence import CORRECT_DIGIT_POINTS, following, score_for

Cell = tuple[int, int]

# One link per piece on the board is the most a chain can ever have.
MAX_LINKS = 5

# How much a bite is discounted per step away. Gentle, because the term is
# in real points now and walking ten steps of a 150-turn game costs about
# ten points, not two thirds of the prize. It cannot be 1.0 even so: a
# flat term has no gradient, nothing pulls the snake *towards* a run, and
# eating collapses to 0.14 bites a game. Swept against `GreedyStrategy`
# over 200 games apiece -- 0.975: 75.2%, 0.98: 79.0%, 0.985: 81.5%,
# 0.99: 80.5%, 0.995: 76.5%, 0.998: 66.0%.
DEFAULT_DECAY = 0.985


@dataclass(frozen=True)
class Chain:
    """A run of bites: the cells in the order they would be eaten, and
    what the run is worth from where we are standing."""

    cells: tuple[Cell, ...]
    value: float

    @property
    def target(self) -> Cell:
        """The bite to actually head for. The rest of the chain is why."""
        return self.cells[0]


def best_chain(
    digits: dict[Cell, int],
    wanted: int,
    reach: dict[Cell, int],
    decay: float | None = None,
) -> Chain | None:
    """The most valuable run of bites we could start, or None if every
    one of them would cost more than it pays."""
    runs = _runs(digits, wanted, reach, DEFAULT_DECAY if decay is None else decay)
    worthwhile = [run for run in runs if run.value > 0]
    return max(worthwhile, key=lambda run: run.value, default=None)


def _runs(
    digits: dict[Cell, int], wanted: int, reach: dict[Cell, int], decay: float
) -> list[Chain]:
    """One candidate run per piece we could reach and start on."""
    return [
        _chain_from(cell, digits, wanted, reach, decay)
        for cell in digits
        if cell in reach
    ]


def _chain_from(
    start: Cell,
    digits: dict[Cell, int],
    wanted: int,
    reach: dict[Cell, int],
    decay: float,
) -> Chain:
    """The run beginning by eating whatever is on `start` -- which may
    cost 500 -- and following the cycle up through the board.

    Every link has to be somewhere we could actually get to, not just the
    first: a piece walled off behind our own body is no use as the second
    bite of a plan either.
    """
    digit = digits[start]
    distance = reach[start]
    value = score_for(digit, wanted) * decay ** distance
    cells, used, cell = [start], {start}, start
    while len(cells) < MAX_LINKS:
        digit = following(digit)
        nxt = _nearest(cell, digit, digits, used, reach)
        if nxt is None:
            break
        distance += _manhattan(cell, nxt)
        value += digit * CORRECT_DIGIT_POINTS * decay ** distance
        cells.append(nxt)
        used.add(nxt)
        cell = nxt
    return Chain(tuple(cells), value)


def _nearest(
    origin: Cell,
    digit: int,
    digits: dict[Cell, int],
    used: set[Cell],
    reach: dict[Cell, int],
) -> Cell | None:
    candidates = [
        cell
        for cell, value in digits.items()
        if value == digit and cell not in used and cell in reach
    ]
    return min(candidates, key=lambda cell: _manhattan(origin, cell), default=None)


def _manhattan(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

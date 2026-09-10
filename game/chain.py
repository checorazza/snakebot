"""Planning a run of bites.

Only the digit we are allowed to eat moves the cycle on. A wrong one is a
500-point fine that changes nothing, so there is no buying your way into
the cycle -- a run has to *start* on the digit we already want, and every
link after it is a correct bite: `wanted`, then `wanted + 1`, then
`wanted + 2`, while the board happens to hold them.

That makes runs rarer and much more valuable than a single bite. Five of
the nine digits are out at any time, so the piece we need is missing well
over a third of the time, and when it is missing there is nothing to do
but hold ground: the board only changes when a piece is taken, by either
snake, and we cannot take one to make that happen. Paying 500 to clear a
piece and hope its replacement is the digit we want is a losing trade at
any digit -- a one-in-nine shot at 900 for a certain 500 -- so nothing
here proposes it. Wrong bites remain worth taking for one reason only,
and it is not planned here: they deny the *opponent* a piece, which
`game.search`'s food term prices directly.

A chain's worth is what its bites pay, each discounted by how far off it
is -- `decay ** steps`. Distance to the first link is the real path (the
caller's BFS); between links it is Manhattan, which is what the old
two-hop target selection used and is close enough for ranking.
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
# Swept under the confirmed rules against `GreedyStrategy`, 300 games
# apiece: 0.90 scores 49.8%, 0.95 50.7%, 0.985 47.0%, 0.995 44.7%. The
# win rates are inside the noise of each other but the bite counts are
# not -- 0.65 a game at 0.90 and 0.95, against 0.39 at 0.995 -- because a
# gentle discount flattens the term and leaves nothing pulling the snake
# towards a run. The old 0.985 was tuned when a run could be bought into
# and had to reach much further to be worth it.
DEFAULT_DECAY = 0.95

# A tempting idea that does not work, recorded so it isn't tried twice.
# A 1 pays 100, against a territory term worth up to 55 and a space term
# worth up to 100, so the bot declines cheap digits -- and yet eating the
# 1 is the only route to the 9. Paying a bonus for advancing the cycle
# looks like the fix and is worse at every size: 200 and 400 both drop
# eating from 0.65 bites a game to 0.22, and the score with it.
#
# The reason is the one `game.search`'s FOOD_WEIGHT comment gives. This
# term is what *approaching* a run is worth, and `ThreePlySearch._advanced`
# pays what taking one is actually worth. Inflate one and not the other
# and the bot plays the gap: it sits beside food, collecting the promise
# rather than the points. Any option value for cycle position has to be
# credited in both places or in neither.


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
    """The most valuable run of bites we could take, or None when the
    digit we want isn't on the board -- which is the usual case."""
    runs = _runs(digits, wanted, reach, DEFAULT_DECAY if decay is None else decay)
    return max(runs, key=lambda run: run.value, default=None)


def _runs(
    digits: dict[Cell, int], wanted: int, reach: dict[Cell, int], decay: float
) -> list[Chain]:
    """One candidate run per copy of the wanted digit we could reach. A
    run can only open on that digit; nothing else advances the cycle."""
    return [
        _chain_from(cell, digits, wanted, reach, decay)
        for cell, digit in digits.items()
        if digit == wanted and cell in reach
    ]


def _chain_from(
    start: Cell,
    digits: dict[Cell, int],
    wanted: int,
    reach: dict[Cell, int],
    decay: float,
) -> Chain:
    """The run beginning by eating the wanted digit on `start` and
    following the cycle up through the board.

    Every link has to be somewhere we could actually get to, not just the
    first: a piece walled off behind our own body is no use as the second
    bite of a plan either.
    """
    digit = wanted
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

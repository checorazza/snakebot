"""The star, and the fifty turns it buys.

The v10 rule (28 Oct 2026) puts a `⭐` on the board now and then. Moving
onto it feeds like a `*` -- `STAR_POINTS` times our multiplier and a
cell of growth, outside the digit cycle -- and makes the snake
**invincible for its next `STAR_TURNS` turns**. Eating another while
invincible restarts the count rather than adding to it. The payload
carries what is left as `invincible_1`/`invincible_2`, and every turn
counts down whatever we spend it on, including a shot, an invalid
action or a timeout.

What invincibility is worth is not the points. It is that **nothing
costs anything**:

* Running into the edge, a `#` or our own body leaves us standing where
  we were, and that is all: no 500, no score wipe, no tail shed, and it
  does not spend the one crash that is allowed to be expensive
  (`game.crash`).
* Bombs still go off as we come near, but they take nothing
  (`game.bombs`).
* A digit eaten out of order costs nothing and still grows us.
* An invalid action costs nothing. Ten timeouts still lose the match.
* A shot still costs its 5000, because that is spending and not losing.

And one thing it is worth beyond safety: **running into the rival cuts
them like a shot, for free** -- from the cell we hit to the end of their
tail, those cells becoming `*` that either snake may eat
(`game.shooting`). We stay put and they lose no points. It works even
against a rival who is invincible too, which is the only way an
invincible snake can be cut at all: a *shot* at one stops dead and cuts
nothing, and the shooter still pays.

So the sign of everything flips for fifty turns. The board stops being
a place that punishes mistakes and becomes one where the only costs
left are the turn itself and the points we choose to spend.

**Where it appears is the other half of the rule, and it is the half
that decides who gets it.** There is never more than one until the
frenzy, it is placed on a free cell *equidistant from both heads* --
Manhattan, obstacles ignored -- and as close in as the board allows. It
is a dead heat by construction, which is to say the snake that commits
first takes it, and the one that hesitates has conceded fifty turns.
"""
from __future__ import annotations

Cell = tuple[int, int]

# What the star pays when eaten -- the same as any other loose food --
# and how many of our own turns it buys.
STAR_POINTS = 100
STAR_TURNS = 50

# The first star waits for this many rounds; after an invincibility runs
# out, the next one waits this many more.
FIRST_STAR_ROUND = 20
RESPAWN_ROUNDS = 20

# With this much clock left -- the same moment the bombs go for good --
# the board fills with `FRENZY_STARS` at once, each replaced the instant
# it is eaten, for the rest of the match. Both snakes can be invincible
# then, and invincible snakes cut each other.
FRENZY_FROM = 100
FRENZY_STARS = 10


def is_invincible(turns_left: int) -> bool:
    """Whether a snake with this many turns left is untouchable."""
    return turns_left > 0


def after_a_turn(turns_left: int) -> int:
    """The counter after one of that snake's turns, whatever it spent it
    on -- a move, a shot, a rejected action or a timeout all count."""
    return max(0, turns_left - 1)


def after_eating(turns_left: int) -> int:
    """The counter once a star has been eaten. A restart, not a top-up:
    fifty from here however many were left."""
    return STAR_TURNS


def in_frenzy(remaining_moves: int | None) -> bool:
    """Whether the board is in the last hundred moves, when stars stop
    being one at a time."""
    return remaining_moves is not None and remaining_moves <= FRENZY_FROM


def stars_wanted(remaining_moves: int | None) -> int:
    """How many stars the board should be holding right now, leaving
    aside when the next single one is due."""
    return FRENZY_STARS if in_frenzy(remaining_moves) else 1


def distance(a: Cell, b: Cell) -> int:
    """The measure the server places stars by: Manhattan, straight over
    whatever is in the way. Not the king's move the bombs use, and not
    the path length anything else here cares about."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def fair_cells(free: list[Cell], heads: tuple[Cell, Cell]) -> list[Cell]:
    """The free cells a single star may be placed on: as even-handed as
    the board allows, and among those the nearest in.

    "The same distance from both heads" cannot always be had, and that
    is arithmetic rather than bad luck. A cell is equidistant only when
    `(row + col)` has the same parity for both heads -- the two sums
    differ by `d1 - d2`, so an exact tie needs them even apart. The
    starting position alone is often the wrong parity, and on those
    boards no cell on the board is a true tie.

    So the rule's "as close as the board allows" is read as: the
    smallest imbalance available first, then the shortest run in. On a
    matching parity that is an exact tie and the race is dead even; on
    the other it is one step of head start, which is the least the board
    can offer.
    """
    scored = [(abs(_gap(cell, heads)), distance(cell, heads[0]), cell) for cell in free]
    if not scored:
        return []
    best = min(scored)[:2]
    return [cell for imbalance, reach, cell in scored if (imbalance, reach) == best]


def _gap(cell: Cell, heads: tuple[Cell, Cell]) -> int:
    """How much nearer `cell` is to one head than the other."""
    return distance(cell, heads[0]) - distance(cell, heads[1])

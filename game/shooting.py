"""Shooting: the second thing a turn can be, and the first that costs
more than it is likely to pay.

The v9 rule (21 Oct 2026) adds `{"action": "shoot", "direction": ...}`
in place of a move. The snake stays where it is and a shot flies from
its head in a straight line. It passes over our own body, the food, the
`X` and the bombs -- setting none of them off -- and stops at the board
edge, at a `#` (walls are cover) or at the first cell of the opponent.

A hit cuts them from that cell to the end of their tail; hitting the
head leaves them one cell long. The cut cells become `*`, which **either
snake may eat** for `SHOT_FOOD_POINTS` times the eater's multiplier and
a cell of growth. Cut cells inside a blast zone simply vanish
(`game.bombs`).

What it costs is `SHOT_COST`, hit or miss, and a score of at least that
much to fire at all -- below it the shot does not go off and the turn is
an invalid action worth `INVALID_ACTION`.

What it does *not* do is take a single point off the opponent. Being
shot is not a crash: no wipe, no 500, and it does not spend their first
crash. They lose length and nothing else.

That last paragraph is the whole strategic problem with it, and it is
worth writing down before anyone reaches for this as a weapon:

* **5000 is one and a half bites.** At the multipliers these matches
  reach, a digit pays two to three thousand. The shot has to earn that
  back on its own.
* **The food it makes is mostly theirs.** The `*` appears where their
  body was, so their head is next to it and ours is a board away. The
  rules page says as much: they may race back and recover their own
  tail.
* **Short is not obviously worse.** Since v7 a crash cuts a snake to
  three cells and it plays on perfectly well; length buys little on a
  20-30 board. Cutting them may hand them mobility.
* **It costs the turn as well.** Standing still for a move is a move not
  spent on the digit race, which is what these matches are decided by.

So `game.search` prices it like anything else and `worth_shooting`
applies a floor underneath that: a shot has to look better than the move
it replaces by a clear margin before it is taken, because the downside
is certain and the upside is shared with the snake we are shooting at.
"""
from __future__ import annotations

from game.board import Board
from game.direction import Direction, step

Cell = tuple[int, int]

_UNREACHED = float("inf")

# What a shot costs, hit or miss, and the score needed to fire one.
SHOT_COST = 5000
MIN_SCORE_TO_SHOOT = SHOT_COST

# Firing with less than that does not shoot: it is a rejected action and
# costs what any other invalid move does.
INVALID_ACTION = -500

# How far past break-even a shot has to look before it is taken.
#
# `shot_payoff` is already net of the 5000, so zero would be the
# arithmetic answer. It is not the honest one: `our_share` assumes we
# win every cell we are nearer to, while the snake we just cut is
# standing at the near end of its own tail and moving. The cushion is
# for that optimism, not for the lost turn, which at these multipliers
# is worth a few dozen points.
#
# What the arithmetic does say is that shooting is a late-game move and
# not a never. Break-even is 5000 / (100 x multiplier) cells won: fifty
# at x1, which is more cells than a snake has; seven at x7; four at x12.
# These matches reach x7 to x15, so the question is real -- just only
# in the half of the match where the multiplier has climbed and the
# opponent has grown something worth cutting.
SHOT_MARGIN = 2000

# What one cell of shot food pays whoever eats it, times their
# multiplier. Either snake may; it is not part of the digit cycle, so
# there is no wrong-order penalty, and it is never replaced.
SHOT_FOOD_POINTS = 100


def can_shoot(score: int) -> bool:
    """Whether we have the points to fire at all."""
    return score >= MIN_SCORE_TO_SHOOT


def flight(
    board: Board,
    head: Cell,
    direction: Direction,
    walls: frozenset[Cell],
    theirs: frozenset[Cell],
) -> tuple[Cell, ...]:
    """The cells the shot crosses, in order, up to and including what it
    hits.

    It stops at the board edge, at a `#` -- walls are cover, and the
    wall cell is not returned because nothing there is hit -- or at the
    first cell of the opponent, which *is* returned, because that is the
    cell the cut starts from. Everything else on the board is flown
    over: our own body, digits, pickups and bombs alike.
    """
    path: list[Cell] = []
    cell = step(head, direction)
    while board.in_bounds(*cell):
        if cell in walls:
            break
        path.append(cell)
        if cell in theirs:
            break
        cell = step(cell, direction)
    return tuple(path)


def hit_cell(
    board: Board,
    head: Cell,
    direction: Direction,
    walls: frozenset[Cell],
    theirs: frozenset[Cell],
) -> Cell | None:
    """The opponent cell this shot lands on, or None for a miss."""
    path = flight(board, head, direction, walls, theirs)
    return path[-1] if path and path[-1] in theirs else None


def cuts(target_invincible: bool) -> bool:
    """Whether a *shot* at a snake in this state cuts anything.

    It does not if a star is in them: the shot stops where it hits and
    takes nothing, and the shooter still pays the 5000 (`game.star`).
    Ramming an invincible snake is the only thing that cuts one, and
    that is a move rather than a shot.
    """
    return not target_invincible


def severed(body: tuple[Cell, ...], hit: Cell) -> tuple[Cell, ...]:
    """The cells a hit on `hit` cuts away: that one and everything behind
    it, with `body` ordered head first.

    Except the head, which never goes. The rule reads "from the hit cell
    to the end of its tail", and taken literally a head hit would leave
    nothing at all -- but the page is explicit that it "leaves just the
    head (a snake of length 1)", and its worked example shows a
    three-cell snake hit on the head keeping the head and shedding two.
    So the cut starts one behind the head at the earliest.
    """
    if hit not in body:
        return ()
    return body[max(body.index(hit), 1):]


def shot_food_value(cells: int, multiplier: int) -> int:
    """What `cells` of shot food are worth to whoever eats them -- which
    may be either snake, so this is never wholly ours."""
    return cells * SHOT_FOOD_POINTS * multiplier


def our_share(
    cut: tuple[Cell, ...],
    reach: dict[Cell, int],
    their_reach: dict[Cell, int] | None,
) -> tuple[Cell, ...]:
    """Which of the cut cells we would actually get to first.

    The point of asking. A cut turns their tail into `*` that either of
    us may eat, and their head is standing at the near end of it while
    ours is wherever it was -- so the gross value of a shot and the
    value *to us* are rarely the same number. Cells neither of us can
    reach count for nobody.
    """
    return tuple(cell for cell in cut if _ours(cell, reach, their_reach))


def _ours(cell: Cell, reach: dict[Cell, int], their_reach: dict[Cell, int] | None) -> bool:
    """Whether we get to `cell` before they do. Unreachable to us counts
    for nobody; no opponent at all makes every reachable cell ours."""
    if cell not in reach:
        return False
    return their_reach is None or reach[cell] < their_reach.get(cell, _UNREACHED)


def shot_payoff(
    cut: tuple[Cell, ...],
    reach: dict[Cell, int],
    their_reach: dict[Cell, int] | None,
    multiplier: int,
) -> int:
    """What firing this shot is worth to us, net of what it costs.

    The gross is the shot food we would win the race to, at our own
    multiplier; the cost is `SHOT_COST`, paid whether or not anything is
    hit. Negative -- which it almost always is -- means the shot loses
    points outright, before the lost turn is even counted.
    """
    mine = our_share(cut, reach, their_reach)
    return shot_food_value(len(mine), multiplier) - SHOT_COST

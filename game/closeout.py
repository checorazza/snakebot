"""Ending the match on purpose: the one move worth playing *because* it
kills us.

A death is not just a fine. It **ends the game on the spot**. Every one
of the 36 deaths across `logs/`, `logs/training data` and `logs/aborted`
is the last event of its file, with the scoreboard frozen where it stood
and `remaining_moves` nowhere near zero -- 233, 236, 220 in the earliest
of them. `training.arena` has always modelled it that way (`play` stops on
`game.dead`); nothing in the bot ever did.

The swing is `DEATH_SWING`: 500 off the snake that dies, 1000 to the one
left standing, confirmed to the point in the logs -- across the ten
deaths of our own and the twenty of theirs in `logs/training data` the
margin moved by exactly -1500 and exactly +1501 respectively, every time,
the extra point being the turn we were paid for moving.

So a side that leads by more than 1500 can **cash the lead in**: walk
into a body, the game ends, and the final margin is `lead - 1500`, which
is positive. Nothing the opponent had left to play can touch it. No
amount of board, food, multiplier or time matters once that line is
crossed.

`rivaluno` wins this way and, as far as the logs show, only this
way. In all twenty games they took from us by dying they led by between
1597 and 3154 when they did it, and in every single one of those
positions they had a legal move left -- one or two free neighbours, and
they drove into a body anyway. Ten of those twenty are the newest logs
in `logs/training data`; it is the whole of their edge.

We never did it once. In **52 of the 108 games** in `logs/training data`
our own lead crossed 1500 at some point and we played on and lost the
game anyway, some of them from absurd heights: +17550, +16894, +14797.
Those are not near-misses, they are finished games that were handed
back.

What this changes, beyond the free wins: the match is no longer decided
at `remaining_moves == 0`. It is a race to a 1500-point margin, and it
ends the moment either side reaches one.
"""
from __future__ import annotations

from game.board import Board
from game.bodies import order_body
from game.direction import Direction, step
from game.safety import SafetyContext

# What dying moves the scoreboard: -500 for the dead snake, +1000 for
# the survivor. `game.search.DEATH_SCORE` is the same number seen from
# the other side.
DEATH_SWING = 1500

# How far past the swing the lead has to be before we cash it in. Zero
# is the mathematically right answer -- a lead of 1501 ends the game at
# +1 -- and the reason to keep the knob is that the margin is read from
# a payload rather than from the server's own books. A cushion buys
# insurance against an off-by-one in the scoring we cannot see, at the
# price of passing up the leads that fall inside it.
DEFAULT_CUSHION = 0


def wins_by_ending_now(lead: int, cushion: int = DEFAULT_CUSHION) -> bool:
    """Whether dying right now ends the match in our favour.

    `lead` is our score minus theirs, before the move. Dying pays the
    swing to the other side, so the game ends at `lead - DEATH_SWING`
    and we need that to be positive.
    """
    return lead - DEATH_SWING > cushion


def fatal_move(context: SafetyContext) -> Direction | None:
    """A move that is certain to kill us, or None if somehow none is.

    "Certain" is doing work here, because two of the ways to die are
    less certain than they look:

    * A `#` is **not** one of them. Butting into the wall costs 500 and
      leaves the snake standing where it was (`game.walls`) -- the one
      hazard that does not kill -- so it cannot end anything.
    * Our own tail is not one either, or at least not provably: whether
      the server lets a head follow the cell a tail is vacating is the
      open question `docs/reglas-del-juego.md` flags, and nothing in
      17,861 logged opportunities settles it. A close-out that turns out
      to be legal is a wasted move at the exact moment the game was won.

    That leaves a preference order rather than a free choice: off the
    board first, since leaving it is the rule's own first clause and has
    no open questions attached; then the opponent's body; then our own,
    tail last.
    """
    head = context.me.head
    board, walls = context.board, context.walls
    theirs = context.opponent.occupied if context.opponent else frozenset()
    mine_without_tail = context.me.occupied - {_tail(context)}

    def kills(cell: tuple[int, int]) -> bool:
        return not board.in_bounds(*cell) or (cell in context.blocked and cell not in walls)

    ranked = sorted(
        (d for d in Direction if kills(step(head, d))),
        key=lambda d: _certainty(step(head, d), board, theirs, mine_without_tail),
    )
    return ranked[0] if ranked else None


def _certainty(
    cell: tuple[int, int],
    board: Board,
    theirs: frozenset[tuple[int, int]],
    mine_without_tail: frozenset[tuple[int, int]],
) -> int:
    """Lower is a surer death -- see `fatal_move` for the order."""
    if not board.in_bounds(*cell):
        return 0
    if cell in theirs:
        return 1
    if cell in mine_without_tail:
        return 2
    return 3  # our own tail, the cell whose rule nobody has pinned down


def _tail(context: SafetyContext) -> tuple[int, int] | None:
    """The cell our tail is about to vacate, as `game.bodies` walks the
    body -- and None when that walk had to guess (`Body.ordered`), since
    a guessed tail is no safer to aim at than a known one."""
    body = order_body(context.me.head, context.me.occupied)
    return body.cells[-1] if body.ordered and len(body) > 1 else None

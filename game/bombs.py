"""Proximity bombs: the first hazard on this board you can set off
without touching.

The v8 rule (14 Oct 2026) puts two big `💣` and five small `🧨` on the
board. They go off when a **head ends its move** inside their reach --
two cells for a big one, one for a small -- measured as a king's move,
`max(|drow|, |dcol|)`, so the blast zone is a 5x5 square around a `💣`
and a 3x3 around a `🧨`.

Going off wipes the score to zero, or costs `EMPTY_HANDED` when there
was nothing to wipe. Everything else about the turn happens anyway: the
move lands, whatever was on the cell is eaten, the tail stays. **An
explosion is not a crash** -- it does not count towards the one crash
that is allowed to be expensive (`game.crash`), it does not shed
anything, and it does not stop the snake.

Three things make this much less frightening than it first reads, and
all three are worth knowing because together they turn the bombs from a
risk to be traded off into a region to be routed around:

* **Nothing edible is ever inside a blast zone.** The server will not
  place food or an `X` within reach of a bomb, nor a bomb within reach
  of either, and v8 made shed tail inside a zone vanish rather than sit
  there. So there is never a reason to enter one: everything worth
  having can be had from outside.
* **Only the head triggers them.** A body follows where the head has
  already been, so a snake that keeps its head out keeps all of itself
  out.
* **They expire.** Once each player has made `BOMB_ROUNDS` moves -- with
  `BOMB_FREE_FROM` moves left on the clock -- every bomb disappears for
  good and the end of the match is played on a clean board.

Which is why `game.safety` treats the zones the way it treats a wrong
digit: struck off the list of moves worth playing, but only while that
leaves something to play. Cornered between a blast zone and a crash, the
zone is usually the cheaper of the two -- it costs the score and nothing
else, where a crash costs the score *and* the tail *and* the move.
"""
from __future__ import annotations

Cell = tuple[int, int]

# The two sizes, and how far each one reaches. Distance is the king's
# move: diagonals count as one, so `reach` is the half-width of a square
# blast zone, not a radius along the axes.
BIG_BOMB = "\U0001f4a3"  # 💣
SMALL_BOMB = "\U0001f9e8"  # 🧨
REACH = {BIG_BOMB: 2, SMALL_BOMB: 1}
BOMB_MARKERS = tuple(REACH)

# How many of each the board carries. Not needed to play -- the bombs are
# read off the board like everything else -- but `training.arena` has to
# deal them.
BIG_BOMBS = 2
SMALL_BOMBS = 5

# What an explosion does to the score: it takes all of it, or charges
# this when the score is already at or below zero. The same shape as the
# first crash, and for the same reason -- there has to be a floor, or a
# bot in debt could walk through a blast zone for free.
EMPTY_HANDED = -500

# Bombs are gone once each side has made this many moves, which is the
# same thing as this many moves left on the shared clock (two sides,
# `game.state.TurnState.moves_left` worth each).
BOMB_ROUNDS = 150
BOMB_FREE_FROM = 100  # `remaining_moves` at or below this means no bombs


def distance(a: Cell, b: Cell) -> int:
    """How far apart two cells are for a bomb: the king's move, since
    diagonals count as one step of reach."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def reaches(bomb: Cell, marker: str, head: Cell) -> bool:
    """Whether a bomb of this size, on this cell, is set off by a head
    ending its move on `head`."""
    return distance(bomb, head) <= REACH[marker]


def triggered(bombs: dict[Cell, str], head: Cell) -> frozenset[Cell]:
    """Every bomb a head on this cell sets off.

    More than one can go off at once -- a head can stand inside two
    zones -- and the rules are explicit that this still costs one score
    and not two. The caller charges once; this says which cells clear.
    """
    return frozenset(
        cell for cell, marker in bombs.items() if reaches(cell, marker, head)
    )


def blast_zone(bombs: dict[Cell, str]) -> frozenset[Cell]:
    """Every cell a head cannot end a move on without something going
    off. Deliberately not clipped to the board: callers intersect it with
    what they are walking over, and an off-board cell is unreachable
    anyway."""
    return frozenset(
        (cell[0] + drow, cell[1] + dcol)
        for cell, marker in bombs.items()
        for drow in range(-REACH[marker], REACH[marker] + 1)
        for dcol in range(-REACH[marker], REACH[marker] + 1)
    )


def score_after_blast(score: int) -> int:
    """The score once a bomb has gone off under us.

    All of it, or the flat `EMPTY_HANDED` when there is nothing to take.
    Unlike a crash there is no first-one-is-different: every explosion
    costs the same, because every one of them is the only one that bomb
    will ever do.
    """
    return 0 if score > 0 else score + EMPTY_HANDED


def blast_cost(score: int) -> int:
    """What an explosion takes off the scoreboard, as a positive number."""
    return score - score_after_blast(score)


def still_armed(remaining_moves: int | None) -> bool:
    """Whether bombs are still on the board with this much clock left.

    None -- a hand-built state with no clock -- counts as armed, which is
    the cautious reading: it keeps the zones avoided rather than walked
    through.
    """
    return remaining_moves is None or remaining_moves > BOMB_FREE_FROM

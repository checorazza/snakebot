"""What crashing costs, now that it no longer ends the match.

The v7 rule (7 Oct 2026) replaces the one thing every other part of this
project was built around. Before it, running a head into a body, an edge,
the opponent or a `#` was the end of the game and a 1500-point swing.
Now it is a turn in the game:

* **The snake does not move.** It stays exactly where it was, the way a
  `#` bump always did -- except that the `#` is no longer a special case.
  All four ways of crashing behave identically, so `game.walls`'s flat
  fine is gone and a wall bump is a crash like any other.
* **It sheds its tail.** It keeps `KEPT_CELLS` -- the head and two more --
  and every cell past that becomes tail food *for the opponent*, drawn
  with their letter in a circle (`game.board.TAIL_FOOD`). A snake already
  down to three cells loses nothing.
* **The first crash wipes the score to zero**; every crash after that is
  the ordinary `LATER_CRASH`. Crashing is never a way out of a negative
  score: at or below zero the first one costs the 500 as well, and still
  spends the one-off.
* **The opponent is paid nothing.** No +1000, no swing. What they get is
  the tail, which is worth having but has to be walked to.
* Falling below `LOSS_FLOOR` ends the match and loses it.

Two consequences worth stating, because they invert earlier reasoning.

Dying on purpose is no longer a way to win. `game.closeout` existed
because a death ended the match and moved the margin 1500, so a lead past
that was already a win. A crash now ends nothing, pays the opponent
nothing, and costs us our whole score the first time -- it is the single
worst move available to a bot that is ahead.

And the cost of a crash is no longer one number. It is our score if we
have not crashed yet and 500 if we have, plus a tail handed over at
`TAIL_FOOD_POINTS` times *their* multiplier per cell. Early, three cells
long and with nothing banked, a crash costs almost nothing. Late, long
and ahead, it costs the match.
"""
from __future__ import annotations

from dataclasses import dataclass

Cell = tuple[int, int]

# What a crash does to the score. The first one takes everything; the
# rest take a flat 500, the same number a wrong digit costs.
LATER_CRASH = -500

# How much of the body survives a crash: the head and two cells behind
# it. Everything past this is shed as food for the other snake.
KEPT_CELLS = 3

# What one shed cell pays whoever is allowed to eat it, times their
# multiplier. The same 100 a digit's face value is counted in, which is
# not a coincidence: it is food like any other except for the ordering.
TAIL_FOOD_POINTS = 100

# Below this the match is over and the side that got there has lost.
LOSS_FLOOR = -2500


def score_after_crash(score: int, first: bool) -> int:
    """The score once this crash has been paid for.

    `first` is whether this is the snake's first crash of the match, which
    is the only thing that changes the price -- and which is not in the
    payload, so somebody has to have been counting (`game.state` carries
    it as `crashed`).

    A first crash wipes a positive score and does nothing else. At zero or
    below there is nothing to wipe and the flat fine applies instead, so
    that crashing cannot be used to clear a debt.
    """
    if first and score > 0:
        return 0
    return score + LATER_CRASH


def crash_cost(score: int, first: bool) -> int:
    """What the crash takes off the scoreboard, as a positive number."""
    return score - score_after_crash(score, first)


def shed(body: tuple[Cell, ...]) -> tuple[Cell, ...]:
    """The cells a crash turns into food for the other snake: everything
    past the first `KEPT_CELLS`, head first. Empty for a short snake."""
    return tuple(body[KEPT_CELLS:])


def kept(body: tuple[Cell, ...]) -> tuple[Cell, ...]:
    """The cells the snake keeps: the head and the two behind it."""
    return tuple(body[:KEPT_CELLS])


def tail_food_value(cells: int, multiplier: int) -> int:
    """What `cells` of shed tail are worth to the snake allowed to eat
    them -- all of them, if it has the moves to walk the whole trail."""
    return cells * TAIL_FOOD_POINTS * multiplier


def is_lost(score: int) -> bool:
    """Whether a score has fallen far enough to end the match."""
    return score < LOSS_FLOOR


@dataclass(frozen=True)
class Crashes:
    """How many times each side has crashed so far this match."""

    mine: int = 0
    theirs: int = 0

    @property
    def my_next_is_first(self) -> bool:
        return self.mine == 0

    @property
    def their_next_is_first(self) -> bool:
        return self.theirs == 0


class CrashLedger:
    """Counts each side's crashes, game by game, by watching heads.

    Whether a snake has crashed yet is the second thing about a match that
    cannot be read off one turn's payload -- the multiplier was the first,
    and the server at least sends that. Here there is nothing to send:
    the board shows the snakes and the scores show totals, and neither
    says how the totals got there.

    Watching the heads settles it, because v7 left exactly one way for a
    head to stay where it was. A crash is the only move that does not move
    the snake, now that the `#` bump is a crash like the rest, so a head
    standing on the same cell one of its own turns later crashed on that
    turn. Both sides move exactly once between two of our turns, so the
    same test reads both.

    What it cannot see is a crash on a turn we never got a payload for --
    a reconnect mid-match leaves the count low, and a count that is too
    low prices our next crash as a score wipe when it is really a 500.
    That is the safe direction to be wrong in: it overstates the cost of
    crashing, and overstating it is what we want anyway.
    """

    def __init__(self) -> None:
        self._heads: dict[str, tuple[Cell | None, Cell | None]] = {}
        self._counts: dict[str, Crashes] = {}

    def observe(self, game_id: str, board, side: str) -> Crashes:
        """Bring the ledger for `game_id` up to date with this turn and
        report it."""
        from game.snake import opponent_snake, own_snake

        me, they = own_snake(board, side), opponent_snake(board, side)
        now = (me.head if me else None, they.head if they else None)
        before = self._heads.get(game_id)
        counted = self._counts.get(game_id, Crashes())
        if before is not None:
            counted = Crashes(
                mine=counted.mine + _stayed(before[0], now[0]),
                theirs=counted.theirs + _stayed(before[1], now[1]),
            )
        self._heads[game_id] = now
        self._counts[game_id] = counted
        return counted

    def forget(self, game_id: str) -> None:
        self._heads.pop(game_id, None)
        self._counts.pop(game_id, None)


def _stayed(before: Cell | None, now: Cell | None) -> int:
    """1 when a head is on the cell it was on a turn ago, which under v7
    means it crashed and nothing else does."""
    return 1 if before is not None and before == now else 0

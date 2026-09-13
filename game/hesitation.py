"""Whether the opponent is actually going for the digit they could take.

The race in `game.chain` assumes a snake within two steps of the edible
digit will bite it on the way past, and that a snake further off is on
its way. The logged opponent often did neither. In one run of ten matches
it closed to two or three cells of the digit and circled there for a
hundred turns, biting -- if at all -- in the last few moves; in the next
run it hovered ten cells off, no nearer than we were, while we waited
beside the digit after it for the opponent to open the window. Two mirror
images, each waiting for the other, and 150-150 after 150 turns. We,
predicting a bite any moment, never went for the digit ourselves.

This module keeps the two facts that settle it, both read off how the
board changes from turn to turn, and folds them into one count:

* turns the opponent has spent within `REACH` steps of the same edible
  digit without taking it -- a racer is there for a turn or two at most;
* turns the window has stood still past `STANDOFF_TURNS` -- nobody has
  eaten, wherever the two snakes are -- counted only while we are behind
  on points. A standoff we are winning or drawing is a result worth
  keeping, and breaking one against a snake hovering near the digit
  mostly hands it the digit: against the frozen copy of the previous bot
  breaking every standoff turned thirteen draws into twelve defeats. One
  we are losing is a defeat already, and going for the digit can only
  improve on it.

`game.chain` adds the larger of the two to the opponent's predicted
arrival, so a snake that has stalled for ten turns is expected to stall
for ten more and the race for the digit reopens, and eases its discount
by the same count, since while nobody is eating the time is worth nothing
elsewhere.

Two readings that measured worse and are recorded so they aren't tried
again. Counting turns the opponent spent *not getting closer* to the
digit, wherever it was, catches the far standoff but also fires on any
racer circling for position: against the frozen copy of the previous bot
it cost seven points of win rate and raised our deaths from 8 to 20 in
200 games, because we kept contesting digits beside a snake that owns
the ground around them. And forgiving the first few stalled turns (a
grace for a snake working round its own coil) lost a bite a game against
an opponent that waits eight turns beside each digit before taking it --
the wait is exactly when the digit is there to be had.

It is the one thing in the bot that remembers anything between turns,
keyed by game so a long live session can hold several games at once;
`bot.snake_bot` asks the strategy to forget a game when it ends.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board
from game.sequence import edible, wanted_from
from game.snake import opponent_snake, own_snake

Cell = tuple[int, int]

# Within this many steps of the edible digit, a snake that wanted it would
# have it by its next move or the one after.
REACH = 2

# Turns the window may stand still before that alone says the opponent is
# not going for the digit. Digits go every ten or twenty turns in a game
# that is being played.
STANDOFF_TURNS = 30


@dataclass(frozen=True)
class Hesitation:
    """What the watch makes of the game so far -- see the module docstring."""

    their_delay: int = 0
    since_bite: int = 0


@dataclass(frozen=True)
class _Sighting:
    """What one turn showed: the edible digit (its cell and value), whether
    the opponent stood within reach of it, and the counts so far."""

    digit: tuple[Cell, int] | None
    near: bool
    stalled: int = 0
    since_bite: int = 0


class OpponentWatch:
    """Follows the opponent's stalling, and the window's, game by game."""

    def __init__(self) -> None:
        self._games: dict[str, _Sighting] = {}

    def observe(self, game_id: str, board: Board, side: str, behind: bool = False) -> Hesitation:
        """Bring the watch on `game_id` up to date with this turn's board
        and report what it says. `behind` is whether we trail on points,
        which is when a standoff is worth breaking."""
        digit, near = _sighting(board, side)
        last = self._games.get(game_id)
        seen = _Sighting(digit, near, _stalled(last, digit), _since_bite(last, digit))
        self._games[game_id] = seen
        standoff = seen.since_bite - STANDOFF_TURNS if behind else 0
        return Hesitation(max(seen.stalled, standoff), seen.since_bite)

    def forget(self, game_id: str) -> None:
        self._games.pop(game_id, None)


def _stalled(last: _Sighting | None, digit: tuple[Cell, int] | None) -> int:
    """The same digit still on the board means nobody took it; if the
    opponent was within reach of it last turn, that was a chance passed
    up. A different digit -- the window moved -- starts the count over,
    and a turn spent out of reach says nothing."""
    if last is None or digit is None or last.digit != digit:
        return 0
    return last.stalled + 1 if last.near else last.stalled


def _since_bite(last: _Sighting | None, digit: tuple[Cell, int] | None) -> int:
    if last is None or digit is None or last.digit != digit:
        return 0
    return last.since_bite + 1


def _sighting(board: Board, side: str) -> tuple[tuple[Cell, int] | None, bool]:
    """The edible digit nearest the opponent, and whether they are within
    `REACH` steps of it. (None, False) without an opponent or a digit."""
    me, they = own_snake(board, side), opponent_snake(board, side)
    wanted = wanted_from(board)
    cells = edible(board, wanted)
    if me is None or they is None or not cells:
        return None, False
    distances = board.distances_from(they.head, me.occupied | they.occupied)
    nearest = min(cells, key=lambda cell: distances.get(cell, float("inf")))
    return (nearest, wanted), distances.get(nearest, float("inf")) <= REACH

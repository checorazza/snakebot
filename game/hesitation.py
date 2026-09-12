"""Whether the opponent actually takes the digit they are standing beside.

The race in `game.chain` assumes a snake within two steps of the edible
digit will bite it on the way past. In ten logged matches against the
same opponent it did not: it closed to two or three cells of the digit
and circled there for a hundred turns, taking it -- if at all -- in the
last few moves of the game. We, predicting it would bite any moment,
waited beside the digit after it. Two of the ten ended 150-150 with no
bite by either side, and the rest with one or two bites apiece; nine of
every ten turns were spent with the opponent nearer the edible digit
than we were, and it eating nothing.

This module keeps the one piece of evidence that settles it: how many
consecutive turns the opponent has spent within `REACH` steps of the
same edible digit without taking it. `game.chain` adds that count to
their predicted arrival, so a snake that has stalled for six turns is
expected to stall for six more, and the race for the digit reopens. A
racing opponent accumulates a turn or two of it at most -- it is within
two steps for exactly that long before it bites -- which the race
absorbs without noticing.

It is the one thing in the bot that remembers anything between turns,
and it is keyed by game so a long live session can hold several games
at once; `bot.snake_bot` asks the strategy to forget a game when it ends.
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


@dataclass(frozen=True)
class _Sighting:
    """What one turn showed: the edible digit (its cell and value), whether
    the opponent stood within reach of it, and the stall count so far."""

    digit: tuple[Cell, int] | None
    near: bool
    stalled: int = 0


class OpponentWatch:
    """Follows the opponent's stalling game by game."""

    def __init__(self) -> None:
        self._games: dict[str, _Sighting] = {}

    def stalled_turns(self, game_id: str, board: Board, side: str) -> int:
        """Bring the watch on `game_id` up to date with this turn's board,
        and say for how many consecutive turns the opponent has been
        within reach of the edible digit without taking it."""
        digit, near = _sighting(board, side)
        stalled = _stalled(self._games.get(game_id), digit)
        self._games[game_id] = _Sighting(digit, near, stalled)
        return stalled

    def forget(self, game_id: str) -> None:
        self._games.pop(game_id, None)


def _stalled(last: _Sighting | None, digit: tuple[Cell, int] | None) -> int:
    """The count after this turn. The same digit still on the board means
    nobody took it; if they were within reach of it last turn, that was a
    chance passed up. A different digit -- the window moved -- starts the
    count over, and a turn they spent out of reach says nothing."""
    if last is None or digit is None or last.digit != digit:
        return 0
    return last.stalled + 1 if last.near else last.stalled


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

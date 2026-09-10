"""Which digit may be eaten next, and what eating one is worth.

Food is numbered now. Only one digit is edible at any moment -- the one
after the last digit *correctly* eaten, counting 1..9 and wrapping 9 back
to 1 -- and it is worth `digit * 100`. Every other digit on the board
costs `WRONG_DIGIT` to touch and does not move the cycle: a wrong bite
buys nothing at all, it is simply a fine.

That inverts the old game twice over. Four of the five pieces on the
board are hazards rather than prizes; and the piece we want is frequently
not on the board, in which case there is no way to make progress and the
right move is to hold position and territory until one turns up. It turns
up because *somebody* eats -- a piece is replaced the moment it is taken,
by either snake -- so the board only moves when the cycle does.

The wanted digit is a property of the *game*, not of the board, so it has
to be carried across turns -- the first thing in this bot that does. Two
sources, in order:

* the `your_turn` payload, if the server states it (see `_DECLARED_KEYS`);
* otherwise `SequenceTracker`, which infers it: our head's new cell is
  where we moved, so whatever digit the previous board had there is what
  we just ate.

`FIRST_WANTED` is 1 on the assumption that the cycle starts at the bottom.
If instead the first piece eaten is free whatever it is, going for the 1
first is still a legal opening under that reading and leaves us in a known
state, so the assumption is safe either way.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from game.board import Board

if TYPE_CHECKING:  # `game.state` imports this module, so only for typing
    from game.state import TurnState

DIGITS = 9
FIRST_WANTED = 1

CORRECT_DIGIT_POINTS = 100  # times the digit itself
TURN_POINTS = 1  # what an ordinary, non-eating move pays
WRONG_DIGIT = -500


def following(digit: int) -> int:
    """The digit that must be eaten after `digit`: one higher, 9 wrapping
    back to 1."""
    return digit % DIGITS + 1


def edible(board: Board, wanted: int) -> list[tuple[int, int]]:
    """The cells holding the one digit that may be eaten. Usually one cell,
    often none at all -- five of the nine digits are on the board, so the
    piece we need is missing better than a third of the time, and then the
    right play is to hold ground rather than to eat something."""
    return [cell for cell, digit in board.food_digits().items() if digit == wanted]


def score_for(digit: int, wanted: int) -> int:
    """What eating `digit` is worth when `wanted` is the edible one."""
    return digit * CORRECT_DIGIT_POINTS if digit == wanted else WRONG_DIGIT


def after_eating(digit: int, wanted: int) -> int:
    """The digit wanted once `digit` has been eaten.

    Only the right digit moves the cycle on. A wrong one costs 500 and
    leaves the target exactly where it was -- so there is no buying your
    way forward, and the only route through the cycle is to find each
    digit in turn.
    """
    return following(wanted) if digit == wanted else wanted


# Field names the server might use to state the wanted digit outright. It
# is not known to send any of them; reading whichever turns up costs
# nothing and saves a round of guessing if one appears.
_DECLARED_KEYS = ("next_digit", "expected_digit", "wanted_digit", "target_digit", "next_food")


def declared_wanted(data: dict) -> int | None:
    """The wanted digit as the payload states it, if it states it."""
    for key in _DECLARED_KEYS:
        digit = _as_digit(data.get(key))
        if digit is not None:
            return digit
    return None


def _as_digit(value: object) -> int | None:
    number = _as_int(value)
    if number is None or not 1 <= number <= DIGITS:
        return None
    return number


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):  # bools are ints, and "True" is not a digit
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


@dataclass(frozen=True)
class Progress:
    """Where both snakes are in their cycles, and what the last turn ate."""

    mine: int = FIRST_WANTED
    theirs: int = FIRST_WANTED


@dataclass(frozen=True)
class _Turn:
    """What the previous turn scored, so this one can tell what the two
    moves in between ate."""

    my_score: int
    their_score: int
    progress: Progress


class SequenceTracker:
    """Follows both cycles across the turns of each game.

    Ours is the one that decides what we may eat; theirs is worth just as
    much, because a digit only they want is one we can take off the board
    to strand them, and a digit we both want is the one-in-nine case where
    the race for it is real.

    Both are knowable exactly rather than guessed, and the score alone
    says it. The two snakes start on the same digit; a side's score moves
    by `digit * 100` when it takes the piece it wanted and by
    `WRONG_DIGIT` when it takes any other. Since only the right bite moves
    the cycle, a jump upward means that side ate the digit it wanted --
    which we already knew -- and anything else means the cycle stands
    still. What was actually swallowed never has to be identified, so no
    board is kept here at all.
    """

    def __init__(self) -> None:
        self._turns: dict[str, _Turn] = {}

    def follow(self, state: TurnState) -> Progress:
        """Where both cycles stand this turn, remembering what is needed
        to work out the next one."""
        progress = self._advanced(state)
        if state.wanted_declared:
            progress = Progress(mine=state.wanted, theirs=progress.theirs)
        self._turns[state.game_id] = _Turn(
            my_score=_my_score(state),
            their_score=_their_score(state),
            progress=progress,
        )
        return progress

    def forget(self, game_id: str) -> None:
        """Drop a finished game, so a long session doesn't accumulate."""
        self._turns.pop(game_id, None)

    def _advanced(self, state: TurnState) -> Progress:
        last = self._turns.get(state.game_id)
        if last is None:
            return Progress()
        return Progress(
            mine=_after_move(last.progress.mine, _my_score(state) - last.my_score),
            theirs=_after_move(last.progress.theirs, _their_score(state) - last.their_score),
        )


def _after_move(wanted: int, gained: int) -> int:
    """The digit a side wants, given what its last move scored. Only a
    bite worth more than an ordinary turn was the right digit, and only
    the right digit moves the cycle."""
    return following(wanted) if gained > TURN_POINTS else wanted


def _my_score(state: TurnState) -> int:
    return state.score_1 if state.side == "A" else state.score_2


def _their_score(state: TurnState) -> int:
    return state.score_2 if state.side == "A" else state.score_1

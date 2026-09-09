"""Which digit may be eaten next, and what eating one is worth.

Food is numbered now. Only one digit is edible at any moment -- the one
after the last digit eaten, counting 1..9 and wrapping 9 back to 1 -- and
it is worth `digit * 100`. Every other digit on the board costs
`WRONG_DIGIT` to touch. That inverts the old game: four of the five
pieces on the board are hazards rather than prizes, and the piece we
actually want is frequently not on the board at all, in which case there
is nothing to eat and the right move is to hold position and territory
until it spawns.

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

from typing import TYPE_CHECKING

from game.board import Board
from game.snake import own_snake

if TYPE_CHECKING:  # `game.state` imports this module, so only for typing
    from game.state import TurnState

DIGITS = 9
FIRST_WANTED = 1

CORRECT_DIGIT_POINTS = 100  # times the digit itself
WRONG_DIGIT = -500

# What the sequence does when a *wrong* digit is eaten is not confirmed
# yet, and it is the one rule here that is guessed rather than known.
# `True` means the cycle follows whatever was last eaten, right or wrong;
# `False` means a wrong bite is punished but leaves the target where it
# was. Only this constant and the branch in `after_eating` depend on it --
# the bot's play does not, because it never intends to eat a wrong digit.
WRONG_BITE_ADVANCES = True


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
    """The digit wanted once `digit` has been eaten."""
    if digit == wanted or WRONG_BITE_ADVANCES:
        return following(digit)
    return wanted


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


class SequenceTracker:
    """Follows the wanted digit across the turns of each game.

    Only our own side is tracked. The opponent is on a cycle of their own
    and we could infer it the same way -- their score jumps by
    `digit * 100`, or by `WRONG_DIGIT`, exactly when they eat -- but
    nothing uses it yet, so it isn't collected.
    """

    def __init__(self) -> None:
        self._wanted: dict[str, int] = {}
        self._boards: dict[str, Board] = {}

    def wanted_for(self, state: TurnState) -> int:
        """The digit `state` must eat next. Remembers the board too, so the
        next turn can tell what this one ate."""
        wanted = state.wanted if state.wanted_declared else self._inferred(state)
        self._wanted[state.game_id] = wanted
        self._boards[state.game_id] = state.board
        return wanted

    def forget(self, game_id: str) -> None:
        """Drop a finished game, so a long session doesn't accumulate."""
        self._wanted.pop(game_id, None)
        self._boards.pop(game_id, None)

    def _inferred(self, state: TurnState) -> int:
        previous = self._boards.get(state.game_id)
        wanted = self._wanted.get(state.game_id, FIRST_WANTED)
        me = own_snake(state.board, state.side)
        if previous is None or me is None:
            return wanted
        eaten = previous.food_digits().get(me.head)
        return after_eating(eaten, wanted) if eaten is not None else wanted

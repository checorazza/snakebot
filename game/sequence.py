"""Which digit may be eaten, and what eating one is worth.

Read off 26 logged matches under the numbered rules, not guessed:

* The board holds exactly five digits at all times, and they are always
  five *consecutive* values counting 1..9 and wrapping 9 round to 1 --
  `12345`, `45678`, `89123`. All 2254 logged frames are of that shape,
  without exception.
* The digit that may be eaten is the one that run starts at, and it is
  therefore written on the board every turn. Nothing has to be tracked or
  inferred: `wanted_from` reads it.
* There is **one cycle, shared**. Both snakes are racing for the same
  digit, and whoever takes it advances the run for both. Every logged
  score jump is exactly `100 x` the start of the run as it stood before
  the bite.
* Taking it pays `digit * 100` and slides the window on by one, so a
  fresh digit -- the one five places ahead -- appears somewhere.
* Taking any of the other four costs `WRONG_DIGIT` and does *not* move
  the cycle. The piece isn't consumed either: the same value reappears
  elsewhere on the board, leaving the window exactly as it was.
* Every logged game opens on 1.

Alongside the digits the board carries two `X` pickups, which are a
different thing entirely: flat 50 points, no growth, and one more step on
the eater's score multiplier. The multiplier is per snake, permanent, and
multiplies food points only -- so its real worth is not the 50 but every
digit still to be eaten, which is why `game.search` prices it against the
bites left in the game rather than against the pickup's face value.

Two things follow that are easy to get backwards. The board always holds
the next five digits we need, in order, so there is always a run to take
and the game is never stuck -- it is a pure race. And because the cycle is
shared, every piece of food is contested by definition; there is no such
thing here as a digit only one side wants.
"""
from __future__ import annotations

from game.board import Board

DIGITS = 9
WINDOW = 5  # how many of them are on the board at once
FIRST_WANTED = 1

CORRECT_DIGIT_POINTS = 100  # times the digit itself, times the multiplier
TURN_POINTS = 1  # what an ordinary, non-eating move pays
WRONG_DIGIT = -500

# A multiplier pickup pays this flat, and raises the eater's multiplier by
# one step for the rest of the match. Both snakes start at `FIRST_MULTIPLIER`
# and each keeps its own; a wrong digit does not reset it.
MULTIPLIER_POINTS = 50
FIRST_MULTIPLIER = 1


def following(digit: int) -> int:
    """The digit that comes after `digit`: one higher, 9 wrapping to 1."""
    return digit % DIGITS + 1


def window_order(start: int) -> tuple[int, ...]:
    """The five digits on a board whose run starts at `start`, in the
    order they become edible: `start`, then the one after, and so on."""
    return tuple((start - 1 + offset) % DIGITS + 1 for offset in range(WINDOW))


def window_start(digits: set[int]) -> int | None:
    """Where a run of five consecutive digits begins, or None if `digits`
    isn't one -- which no logged board has ever been."""
    if len(digits) != WINDOW:
        return None
    return next(
        (start for start in range(1, DIGITS + 1) if set(window_order(start)) == digits),
        None,
    )


def wanted_from(board: Board) -> int:
    """The digit the board says may be eaten."""
    start = window_start(set(board.food_digits().values()))
    return FIRST_WANTED if start is None else start


def edible(board: Board, wanted: int) -> list[tuple[int, int]]:
    """The cells holding the one digit that may be eaten -- normally
    exactly one, since the five on the board are all different."""
    return [cell for cell, digit in board.food_digits().items() if digit == wanted]


def score_for(digit: int, wanted: int, multiplier: int = FIRST_MULTIPLIER) -> int:
    """What eating `digit` is worth when `wanted` is the edible one.

    The multiplier applies to food and to nothing else: a correct digit
    pays `digit * 100 * multiplier`, and the 500-point fine for any other
    digit is flat however high the multiplier has climbed. So is the +1 a
    plain move pays, and so is the 50 a pickup pays.
    """
    if digit != wanted:
        return WRONG_DIGIT
    return digit * CORRECT_DIGIT_POINTS * multiplier


def after_pickup(multiplier: int) -> int:
    """The multiplier once a pickup has been taken: one step up. It only
    ever climbs -- there is nothing in the game that lowers it."""
    return multiplier + 1


def after_eating(digit: int, wanted: int) -> int:
    """The digit wanted once `digit` has been eaten.

    Only the right digit moves the cycle on, and it moves it for *both*
    snakes. A wrong one is a fine that changes nothing: the piece is put
    back somewhere else with the same value on it.
    """
    return following(wanted) if digit == wanted else wanted

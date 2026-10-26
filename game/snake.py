"""Locates a snake's head and body cells on the board for a given side.

Confirmed from real match logs: a snake is drawn as an uppercase head
letter ('A' or 'B', matching `your_turn`'s `side`) with lowercase body
letters trailing it; the opponent uses the other letter pair.

**Unless it is invincible.** v10 (28 Oct 2026) draws a snake that has
eaten a star inverted -- lowercase head, uppercase body -- and the rules
page says in as many words to find the head "by its case *and*
`invincible_N`, not by the case alone". Reading an inverted snake the
old way does not fail loudly: `find_all` returns its body cells where
the head should be, picks the first in reading order, and every distance,
every safe move and every trap check is then computed from a cell the
snake's head is not on. So the flag has to reach this module, and
`game.state.TurnState` carries it from the payload.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board

_UPPER = {"A": "A", "B": "B"}
_LOWER = {"A": "a", "B": "b"}
_OTHER_SIDE = {"A": "B", "B": "A"}


@dataclass(frozen=True)
class Snake:
    head: tuple[int, int]
    occupied: frozenset[tuple[int, int]]  # head + body cells


def markers(side: str, invincible: bool = False) -> tuple[str, str]:
    """(head marker, body marker) for `side`, swapped while invincible."""
    if invincible:
        return _LOWER[side], _UPPER[side]
    return _UPPER[side], _LOWER[side]


def locate(board: Board, side: str, invincible: bool = False) -> Snake | None:
    head_marker, body_marker = markers(side, invincible)
    heads = board.find_all(head_marker)
    if not heads:
        return None
    cells = board.find_all(head_marker, body_marker)
    return Snake(head=heads[0], occupied=frozenset(cells))


def own_snake(board: Board, side: str, invincible: bool = False) -> Snake | None:
    return locate(board, side, invincible)


def opponent_snake(board: Board, side: str, invincible: bool = False) -> Snake | None:
    return locate(board, _OTHER_SIDE[side], invincible)

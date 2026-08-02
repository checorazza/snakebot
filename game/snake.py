"""Locates a snake's head and body cells on the board for a given side.

Confirmed from real match logs: your own snake is drawn as an uppercase
head letter ('A' or 'B', matching `your_turn`'s `side`) with lowercase
body letters trailing it; the opponent uses the other letter pair.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board

_HEAD_MARKER = {"A": "A", "B": "B"}
_BODY_MARKER = {"A": "a", "B": "b"}
_OTHER_SIDE = {"A": "B", "B": "A"}


@dataclass(frozen=True)
class Snake:
    head: tuple[int, int]
    occupied: frozenset[tuple[int, int]]  # head + body cells


def locate(board: Board, side: str) -> Snake | None:
    heads = board.find_all(_HEAD_MARKER[side])
    if not heads:
        return None
    cells = board.find_all(_HEAD_MARKER[side], _BODY_MARKER[side])
    return Snake(head=heads[0], occupied=frozenset(cells))


def own_snake(board: Board, side: str) -> Snake | None:
    return locate(board, side)


def opponent_snake(board: Board, side: str) -> Snake | None:
    return locate(board, _OTHER_SIDE[side])

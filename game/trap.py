"""Detects moves that wall a snake into a pocket it can't get back out of.

A trap, here, is a board configuration where the area reachable from a
candidate move is cut off from the rest of the open board *right now* --
there's no path to whatever free space lies outside it, given the current
walls. That's a stricter, size-independent claim than "this pocket is too
small for my body" (see `Board.reachable_area`'s use in `GreedyStrategy`):
a big, open-looking room can still be a trap if its only connection to the
rest of the board is already sealed off.
"""
from __future__ import annotations

from game.board import Board


def is_trap(board: Board, start: tuple[int, int], blocked: frozenset[tuple[int, int]]) -> bool:
    """Would moving to `start` strand the snake in a pocket with no path out?

    True if the region reachable from `start` doesn't cover every free
    cell on the board -- i.e. some free cell exists that `start` can't
    currently reach, so `start`'s region is walled off from it.
    """
    total_free_cells = board.height * board.width - len(blocked)
    return board.reachable_area(start, blocked) < total_free_cells

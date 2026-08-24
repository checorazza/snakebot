"""Multi-turn move simulation: how many turns ahead can a snake guarantee
to keep moving from a given position, before every path runs out of room?

Both snakes' bodies are treated as static/frozen for the length of the
lookahead -- the board format only marks which cells are occupied, not
the order from head to tail, so there's no way to know which cell a tail
will vacate next turn, or how the opponent will actually move. Freezing
both is the conservative choice for our own body (a real tail might open
up a cell sooner, never later) but an optimistic one about the opponent
(who could also close off a path sooner than modeled here) -- it's a
short-horizon approximation, not a guarantee.
"""
from __future__ import annotations

from game.board import Board
from game.direction import Direction, step


def deepest_survivable(
    board: Board,
    head: tuple[int, int],
    blocked: frozenset[tuple[int, int]],
    depth: int,
) -> int:
    """The longest run of moves (up to `depth`) reachable from `head`,
    trying every possible sequence and keeping the best. Returns `depth`
    itself if at least one sequence survives the whole way; less if every
    sequence runs out of room first.

    `head` occupies its cell for the rest of this call regardless of
    whether `blocked` already says so -- a simulated path can never
    double back through a cell it just simulated moving through.
    """
    if _is_dead_end(board, head, depth):
        return 0

    blocked = blocked | {head}
    best = 0
    for direction in Direction:
        next_head = step(head, direction)
        if _is_unreachable(board, next_head, blocked):
            continue
        survived = 1 + deepest_survivable(board, next_head, blocked, depth - 1)
        best = max(best, survived)
        if best == depth:
            break  # can't do better than surviving the whole requested horizon
    return best


def _is_dead_end(board: Board, head: tuple[int, int], depth: int) -> bool:
    return depth <= 0 or not board.in_bounds(*head)


def _is_unreachable(board: Board, cell: tuple[int, int], blocked: frozenset[tuple[int, int]]) -> bool:
    return not board.in_bounds(*cell) or cell in blocked

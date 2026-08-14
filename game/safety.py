"""The one hard constraint every `Strategy` in `bot.strategy` and
`bot.tactics` must satisfy before applying any other preference: never
choose a move that dies on the very next step if another move doesn't.
Kept as a discard, not a score -- a strategy can rank freely among
`safe_moves`, but must never let a strong preference outweigh a move this
excludes (see `bot.tactics`'s module docstring).

Previously each `Strategy` rebuilt the same "who's on the board, what's
blocked, which directions survive" setup independently, in three separate
places (`bot.strategy`, `bot.tactics`, `game.analysis`). This module is
now the single place that setup lives.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board
from game.direction import Direction, step
from game.snake import Snake, opponent_snake, own_snake
from game.state import TurnState


@dataclass(frozen=True)
class SafetyContext:
    """Everything a per-turn safety/strategy decision starts from: our
    snake, the opponent's (`None` once they're gone), and the union of
    cells a move can't step into."""

    board: Board
    me: Snake
    opponent: Snake | None
    blocked: frozenset[tuple[int, int]]

    @property
    def safe_moves(self) -> list[Direction]:
        """Directions that stay on the board and don't immediately
        collide with a wall or either snake's body -- i.e. don't die on
        the very next move."""
        head = self.me.head
        return [
            d
            for d in Direction
            if self.board.in_bounds(*step(head, d)) and step(head, d) not in self.blocked
        ]

    @classmethod
    def for_turn(cls, state: TurnState) -> "SafetyContext | None":
        """`None` when we have no snake on the board at all (e.g.
        already eliminated) -- callers fall back to an arbitrary
        direction in that case, same as before this was centralized."""
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return None
        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        return cls(board=board, me=me, opponent=opponent, blocked=blocked)

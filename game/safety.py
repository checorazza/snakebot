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
    snake, the opponent's (`None` once they're gone), the union of cells
    a move can't step into, and the cells the opponent can take from us
    on their next move (`contested`)."""

    board: Board
    me: Snake
    opponent: Snake | None
    blocked: frozenset[tuple[int, int]]
    contested: frozenset[tuple[int, int]] = frozenset()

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

    def space_after(self, direction: Direction, *, contested: bool = True) -> int:
        """How many cells we could still reach after moving `direction`.

        With `contested=True` (the default) the opponent's next-move
        cells count as walls, which is what makes this a *survivable*
        space rather than a hopeful one -- see `contested`.
        """
        extra = self.contested if contested else frozenset()
        return self.board.reachable_area(step(self.me.head, direction), self.blocked | extra)

    @property
    def uncontested_moves(self) -> list[Direction]:
        """Safe moves that still leave room for our whole body once the
        opponent has taken whatever cell they like -- the filter every
        tactic applies before it starts preferring things. Empty when
        every safe move can be squeezed that hard; callers fall back to
        the roomiest one instead of pretending there's a good option."""
        need = len(self.me.occupied)
        return [d for d in self.safe_moves if self.space_after(d) >= need]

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
        return cls(
            board=board,
            me=me,
            opponent=opponent,
            blocked=blocked,
            contested=_contested_cells(board, opponent, blocked),
        )


def _contested_cells(
    board: Board, opponent: Snake | None, blocked: frozenset[tuple[int, int]]
) -> frozenset[tuple[int, int]]:
    """The free cells the opponent's head can move into on their next turn.

    Moves alternate rather than resolve simultaneously -- `remaining_moves`
    drops by one per side in every logged match -- so the opponent always
    answers our move before we get another one. Every cell touching their
    head is therefore theirs to take the moment we commit, which is
    exactly how the logged deaths happened: in seven of eight, the move
    we played had ~200 cells of room by a static count and 1 once the
    opponent's reply was allowed for, while another safe move kept 200
    either way.
    """
    if opponent is None:
        return frozenset()
    head = opponent.head
    reachable = {step(head, d) for d in Direction if board.in_bounds(*step(head, d))}
    return frozenset(reachable - blocked)

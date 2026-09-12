"""Typed view over a `your_turn` event's data payload."""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board, parse_size
from game.sequence import wanted_from


@dataclass
class TurnState:
    game_id: str
    turn_token: str
    board: Board
    side: str
    score_1: int
    score_2: int
    remaining_moves: int = 0
    # How many consecutive turns the opponent has spent within reach of the
    # edible digit without taking it -- the one fact about a game that has
    # to be carried between turns (`game.hesitation`). The payload doesn't
    # say it; `bot.tactics.TacticalStrategy` fills it in before deciding.
    their_delay: int = 0

    @property
    def wanted(self) -> int:
        """The digit that may be eaten -- the start of the run of five the
        board holds. Shared with the opponent: one cycle, not two."""
        return wanted_from(self.board)

    @property
    def moves_left(self) -> int | None:
        """How many more moves we get: `remaining_moves` counts both
        sides' moves and we are about to make one of them. None when the
        payload didn't say (a hand-built state), meaning no horizon."""
        return (self.remaining_moves + 1) // 2 if self.remaining_moves > 0 else None

    @classmethod
    def from_event_data(cls, data: dict) -> "TurnState":
        return cls(
            game_id=data["game_id"],
            turn_token=data["turn_token"],
            board=board_from_event_data(data),
            side=data.get("side", ""),
            score_1=data.get("score_1", 0),
            score_2=data.get("score_2", 0),
            remaining_moves=data.get("remaining_moves", 0),
        )


def board_from_event_data(data: dict) -> Board:
    """The board a `your_turn`/`game_over` payload describes.

    The single way to build one from a payload, so nothing has to
    remember to pass the declared size along -- `gui` renders boards from
    the same payloads and would otherwise lose the padding that size
    buys (see `game.board`).
    """
    return Board.parse(data.get("board", ""), _declared_size(data))


def _declared_size(data: dict) -> tuple[int, int] | None:
    """The board's shape as the payload states it, if it states it.

    `board_size` ("15x18") is the current field. Earlier payloads carried
    the same thing as separate `rows`/`cols` integers instead, and every
    match in `logs/` is in that older shape -- replaying one has to keep
    working, so both are read. Neither is required: without them the board
    string still describes its own dimensions, just without the padding
    safety net (see `game.board`).
    """
    return parse_size(data.get("board_size")) or _legacy_size(data)


def _legacy_size(data: dict) -> tuple[int, int] | None:
    rows, cols = data.get("rows"), data.get("cols")
    if isinstance(rows, int) and isinstance(cols, int) and rows > 0 and cols > 0:
        return rows, cols
    return None

"""Typed view over a `your_turn` event's data payload."""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board, parse_size
from game.sequence import FIRST_WANTED, declared_wanted


@dataclass
class TurnState:
    game_id: str
    turn_token: str
    board: Board
    side: str
    score_1: int
    score_2: int
    remaining_moves: int = 0
    # The digit we must eat next (see `game.sequence`). The server is not
    # known to state it; when it doesn't, `wanted_declared` stays False and
    # `bot.snake_bot` fills the field in from what we have eaten so far.
    wanted: int = FIRST_WANTED
    wanted_declared: bool = False
    # Where the opponent is in their own cycle. Knowable exactly from
    # their score jumps (see `game.sequence.SequenceTracker`), and filled
    # in by `bot.snake_bot` alongside `wanted`.
    their_wanted: int = FIRST_WANTED

    @classmethod
    def from_event_data(cls, data: dict) -> "TurnState":
        declared = declared_wanted(data)
        return cls(
            game_id=data["game_id"],
            turn_token=data["turn_token"],
            board=board_from_event_data(data),
            side=data.get("side", ""),
            score_1=data.get("score_1", 0),
            score_2=data.get("score_2", 0),
            remaining_moves=data.get("remaining_moves", 0),
            wanted=declared if declared is not None else FIRST_WANTED,
            wanted_declared=declared is not None,
            their_wanted=_declared_their_wanted(data),
        )


def _declared_their_wanted(data: dict) -> int:
    """The opponent's place in their own cycle, if the payload states it.

    The live server isn't known to, and `game.sequence.SequenceTracker`
    works it out from their score jumps instead; `training.arena` states
    it because it knows.
    """
    digit = declared_wanted({"next_digit": data.get("their_next_digit")})
    return digit if digit is not None else FIRST_WANTED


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

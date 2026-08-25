"""Typed view over a `your_turn` event's data payload."""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board


@dataclass
class TurnState:
    game_id: str
    turn_token: str
    board: Board
    side: str
    score_1: int
    score_2: int
    remaining_moves: int = 0

    @classmethod
    def from_event_data(cls, data: dict) -> "TurnState":
        return cls(
            game_id=data["game_id"],
            turn_token=data["turn_token"],
            board=Board.parse(data.get("board", "")),
            side=data.get("side", ""),
            score_1=data.get("score_1", 0),
            score_2=data.get("score_2", 0),
            remaining_moves=data.get("remaining_moves", 0),
        )

"""Formats a one-line status string from a `your_turn`/`game_over` payload."""
from __future__ import annotations

from client.protocol import Event


def format_status(event: str, data: dict) -> str:
    player_1 = data.get("player_1", "?")
    player_2 = data.get("player_2", "?")
    score_1 = data.get("score_1", 0)
    score_2 = data.get("score_2", 0)

    if event == Event.GAME_OVER:
        winner = data.get("winner", "?")
        return f"GAME OVER — winner: {winner}  |  {player_1}: {score_1}   {player_2}: {score_2}"

    remaining = data.get("remaining_moves", "?")
    return f"{player_1}: {score_1}   {player_2}: {score_2}   (moves left: {remaining})"

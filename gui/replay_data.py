"""Parses a saved `game_<id>.log` file back into a list of turns.

Log lines are written by `history.GameHistory`: `"< " + json.dumps(message)`
for received events, `"> " + json.dumps(message)` for sent actions. Only
the received `your_turn`/`game_over` events carry a board to render.
"""
from __future__ import annotations

import json
from pathlib import Path

from client.protocol import Event

_RENDERABLE_EVENTS = {Event.YOUR_TURN, Event.GAME_OVER}


def load_turns(log_path: Path) -> list[tuple[str, dict]]:
    turns = []
    # utf-8 to match what `history.game_history` writes: the board can
    # carry characters the platform default cannot read back.
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("< "):
            continue
        message = json.loads(line[2:])
        event = message.get("event")
        if event in _RENDERABLE_EVENTS:
            turns.append((event, message.get("data", {})))
    return turns


def summarize(log_path: Path) -> dict:
    """One-line-able outcome of a match, for a list of saved logs to pick from."""
    turns = load_turns(log_path)
    if not turns:
        return {
            "turns": 0,
            "player_1": "?",
            "player_2": "?",
            "score_1": 0,
            "score_2": 0,
            "winner": None,
        }

    _, first_data = turns[0]
    last_event, last_data = turns[-1]
    return {
        "turns": len(turns),
        "player_1": first_data.get("player_1", "?"),
        "player_2": first_data.get("player_2", "?"),
        "score_1": last_data.get("score_1", 0),
        "score_2": last_data.get("score_2", 0),
        "winner": last_data.get("winner") if last_event == Event.GAME_OVER else None,
    }

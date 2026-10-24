"""Wire-protocol constants for the Code Challenge server.

Every message is JSON: `{"event": ..., "data": ...}` from the server and
`{"action": ..., "data": ...}` from the bot.
"""
from __future__ import annotations


class Event:
    LIST_USERS = "list_users"
    CHALLENGE = "challenge"
    YOUR_TURN = "your_turn"
    GAME_OVER = "game_over"
    ERROR = "error"


class Action:
    ACCEPT_CHALLENGE = "accept_challenge"
    MOVE = "move"
    SHOOT = "shoot"  # v9: in place of a move, see `game.shooting`
    CHALLENGE = "challenge"

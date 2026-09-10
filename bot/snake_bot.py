"""Ties the websocket protocol to Snake-specific game logic."""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from bot.matchmaking import ChallengePolicy
from bot.strategy import Strategy
from client.protocol import Action, Event
from client.websocket_client import WebSocketClient
from game.sequence import SequenceTracker
from game.state import TurnState
from history.game_history import GameHistory

logger = logging.getLogger(__name__)

# Fires for `your_turn`/`game_over`, after they're handled -- lets an
# observer (e.g. a GUI) watch the games being played without the bot
# knowing anything about how they're displayed.
UpdateHook = Callable[[str, dict], None]

_RENDERABLE_EVENTS = (Event.YOUR_TURN, Event.GAME_OVER)


class SnakeBot:
    def __init__(
        self,
        strategy: Strategy,
        history: GameHistory | None = None,
        on_update: UpdateHook | None = None,
        challenges: ChallengePolicy | None = None,
    ):
        self._strategy = strategy
        self._history = history or GameHistory()
        self._on_update = on_update
        # Default policy accepts everyone, which is what this did before
        # the filter existed -- see `bot.matchmaking`.
        self._challenges = challenges or ChallengePolicy()
        self._client: WebSocketClient | None = None
        # Which digit each game is up to. The board alone doesn't say --
        # it's the one piece of state that has to survive between turns
        # (see `game.sequence`).
        self._sequence = SequenceTracker()
        # list_users has no handler here -- it's informational only,
        # nothing to react to yet -- so it's simply absent from the table.
        self._handlers: dict[str, Callable[[dict], Awaitable[None]]] = {
            Event.CHALLENGE: self._on_challenge,
            Event.YOUR_TURN: self._on_your_turn,
            Event.GAME_OVER: self._on_game_over,
            Event.ERROR: self._on_error,
        }

    def bind(self, client: WebSocketClient) -> None:
        self._client = client

    async def handle_event(self, event: str, data: dict) -> None:
        handler = self._handlers.get(event)
        if handler:
            await handler(data)

        if self._on_update and event in _RENDERABLE_EVENTS:
            self._on_update(event, data)

    async def _on_error(self, data: dict) -> None:
        logger.warning("server error: %s", data)

    async def _on_challenge(self, data: dict) -> None:
        """Accept, unless the challenge filter says otherwise.

        Turning one down means not answering: the protocol has no decline
        action. Either way the opponent's name is logged exactly as the
        server spelled it, which is the string a filter rule has to match.
        """
        opponent = data.get("opponent", "?")
        if not self._challenges.accepts(opponent):
            logger.info(
                "ignoring challenge from %s (%s)", opponent, self._challenges.describe(opponent)
            )
            return

        logger.info("accepting challenge from %s", opponent)
        await self._client.send(
            Action.ACCEPT_CHALLENGE, {"challenge_id": data["challenge_id"]}
        )

    async def _on_your_turn(self, data: dict) -> None:
        state = TurnState.from_event_data(data)
        self._history.log_event(state.game_id, {"event": Event.YOUR_TURN, "data": data})

        progress = self._sequence.follow(state)
        state.wanted, state.their_wanted = progress.mine, progress.theirs
        direction = self._strategy.choose_direction(state)
        move = {
            "game_id": state.game_id,
            "turn_token": state.turn_token,
            "direction": direction.value,
        }
        self._history.log_action(state.game_id, {"action": Action.MOVE, "data": move})
        await self._client.send(Action.MOVE, move)

    async def _on_game_over(self, data: dict) -> None:
        game_id = data.get("game_id")
        if not game_id:
            return
        self._history.log_event(game_id, {"event": Event.GAME_OVER, "data": data})
        self._sequence.forget(game_id)
        self._history.write(
            game_id,
            player_1=data.get("player_1", "?"),
            player_2=data.get("player_2", "?"),
            winner=data.get("winner"),
        )

"""Thin async wrapper around the Code Challenge websocket protocol.

Handles connecting, automatic reconnection and JSON (de)serialization.
Game-specific behaviour lives in the bot layer, not here.

Every message in and out is logged at DEBUG, not INFO: a `your_turn`
payload carries the whole board, so at INFO the terminal was one screenful
of JSON per turn and nothing readable. What the terminal shows instead is
`main._status_reporter`'s one line per game. Nothing is lost -- the raw
messages are still written verbatim to `logs/` by `history.GameHistory`,
and `--log-level DEBUG` style configuration brings them back.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Awaitable, Callable

import websockets

logger = logging.getLogger(__name__)

EventHandler = Callable[[str, dict], Awaitable[None]]

RECONNECT_DELAY_SECONDS = 3


class WebSocketClient:
    def __init__(self, url: str, on_event: EventHandler):
        self._url = url
        self._on_event = on_event
        self._connection = None

    async def send(self, action: str, data: dict) -> None:
        if self._connection is None:
            raise RuntimeError("cannot send before the connection is established")
        message = json.dumps({"action": action, "data": data})
        logger.debug("> %s", message)
        await self._connection.send(message)

    async def run_forever(self) -> None:
        while True:
            try:
                logger.info("connecting to %s", self._url)
                async with websockets.connect(self._url) as connection:
                    self._connection = connection
                    logger.info("connection ready")
                    await self._listen()
            except KeyboardInterrupt:
                logger.info("exiting...")
                break
            except websockets.exceptions.ConnectionClosed as e:
                # Expected and recoverable: connections drop (idle timeouts,
                # server restarts, network blips) -- just reconnect. A full
                # traceback here would look like a crash when it isn't one.
                logger.warning("connection dropped (%s), reconnecting in %ss", e, RECONNECT_DELAY_SECONDS)
                await asyncio.sleep(RECONNECT_DELAY_SECONDS)
            except Exception:
                logger.exception("connection error, retrying in %ss", RECONNECT_DELAY_SECONDS)
                await asyncio.sleep(RECONNECT_DELAY_SECONDS)
            finally:
                self._connection = None

    async def _listen(self) -> None:
        while True:
            raw_message = await self._connection.recv()
            logger.debug("< %s", raw_message)
            message = json.loads(raw_message)
            event = message.get("event")
            data = message.get("data", {})
            if not event:
                continue
            try:
                await self._on_event(event, data)
            except Exception:
                logger.exception("error handling event %s", event)

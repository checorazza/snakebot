"""Entry point: `python main.py <YOUR_BOT_TOKEN>`.

Opens a live GUI window rendering each game as it's played. Falls back to
running headless (just logs) if no display is available.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import threading

from bot.snake_bot import SnakeBot
from bot.strategy import LookaheadStrategy
from client.websocket_client import WebSocketClient
from config import BotConfig
from history.game_history import GameHistory

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    try:
        config = BotConfig.load(sys.argv)
    except ValueError as e:
        print(e)
        return

    window = _try_open_live_window()
    on_update = None
    if window is not None:
        from gui.live_window import BoardUpdate

        on_update = lambda event, data: window.push(BoardUpdate(event=event, data=data))

    bot = SnakeBot(strategy=LookaheadStrategy(), history=GameHistory(), on_update=on_update)
    client = WebSocketClient(config.websocket_url, on_event=bot.handle_event)
    bot.bind(client)

    if window is None:
        asyncio.run(client.run_forever())
        return

    # The bot's asyncio loop and Tkinter's mainloop each want to own their
    # thread; run the bot in the background and let Tkinter block the main
    # thread, which is the only one it's safe to run on.
    threading.Thread(target=lambda: asyncio.run(client.run_forever()), daemon=True).start()
    window.run()


def _try_open_live_window():
    try:
        from gui.live_window import LiveGameWindow

        return LiveGameWindow()
    except Exception:
        logger.warning("GUI unavailable, running headless", exc_info=True)
        return None


if __name__ == "__main__":
    main()

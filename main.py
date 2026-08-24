"""Entry point: `python main.py [YOUR_BOT_TOKEN]`.

Opens a home screen to choose between connecting the bot live or replaying
a saved match -- it no longer connects automatically on startup. Falls
back to connecting immediately (no home screen) if no display is available.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import threading

from bot.snake_bot import SnakeBot
from bot.tactics import TacticalStrategy
from client.websocket_client import WebSocketClient
from config import BotConfig
from history.game_history import GameHistory

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    try:
        config = BotConfig.load(sys.argv)
    except ValueError:
        config = None

    home = _try_open_home_window(config)
    if home is not None:
        home.run()
        return

    # No display: the home screen's buttons can't be clicked, so there's
    # nothing to choose between -- fall back to connecting right away.
    if config is None:
        print("no auth token found: pass it as `python main.py <TOKEN>` or set BOT_TOKEN in a .env file")
        return
    _connect(config, window=_try_open_live_window())


def _try_open_home_window(config: BotConfig | None):
    if config is not None:
        status_text = "Ready to connect."
    else:
        status_text = "No token found. Set BOT_TOKEN in a .env file."

    def on_connect(gui_enabled: bool) -> None:
        window = _try_open_live_window() if gui_enabled else None
        _connect(config, window=window)

    def on_replay() -> None:
        from gui.log_picker import LogPicker
        from gui.replay_window import ReplayWindow

        LogPicker(on_select=lambda log_path: ReplayWindow(log_path).run()).run()

    try:
        from gui.home_window import HomeWindow

        return HomeWindow(
            status_text, can_connect=config is not None, on_connect=on_connect, on_replay=on_replay
        )
    except Exception:
        logger.warning("GUI unavailable, running headless", exc_info=True)
        return None


def _connect(config: BotConfig, window) -> None:
    on_update = None
    if window is not None:
        from gui.live_window import BoardUpdate

        def push_update(event, data):
            window.push(BoardUpdate(event=event, data=data))

        on_update = push_update

    history = GameHistory(our_usernames=config.our_usernames)
    bot = SnakeBot(strategy=TacticalStrategy(), history=history, on_update=on_update)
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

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

from bot.matchmaking import ChallengePolicy
from bot.snake_bot import SnakeBot
from bot.tactics import StrategySelector, TacticalStrategy
from client.protocol import Event
from client.websocket_client import WebSocketClient
from config import BotConfig, LaunchOptions
from game.closeout import DEATH_SWING
from gui.scoreboard import Scoreboard
from history.game_history import GameHistory

logger = logging.getLogger(__name__)


def main() -> None:
    # The scoreboard is the terminal's logging handler, not just a writer
    # beside it -- see `gui.scoreboard` for why it has to be.
    scoreboard = Scoreboard()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[scoreboard])

    try:
        config = BotConfig.load(sys.argv)
    except ValueError:
        config = None

    home = _try_open_home_window(config, scoreboard)
    if home is not None:
        home.run()
        return

    # No display: the home screen's buttons can't be clicked, so there's
    # nothing to choose between -- fall back to connecting right away.
    if config is None:
        print("no auth token found: pass it as `python main.py <TOKEN>` or set BOT_TOKEN in a .env file")
        return
    # Nothing to choose between without a display, so the defaults stand.
    _connect(config, scoreboard, LaunchOptions(), window=_try_open_live_window())


def _try_open_home_window(config: BotConfig | None, scoreboard: Scoreboard):
    if config is not None:
        status_text = "Ready to connect."
    else:
        status_text = "No token found. Set BOT_TOKEN in a .env file."

    def on_connect(options: LaunchOptions) -> None:
        window = _try_open_live_window() if options.show_live_window else None
        _connect(config, scoreboard, options, window=window)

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


def _connect(
    config: BotConfig, scoreboard: Scoreboard, options: LaunchOptions, window
) -> None:
    history = GameHistory(our_usernames=config.our_usernames)
    challenges = ChallengePolicy.from_env()
    _announce(challenges)
    _announce_close_out(options)
    bot = SnakeBot(
        strategy=TacticalStrategy(StrategySelector(close_out=options.close_out)),
        history=history,
        on_update=_status_reporter(window, scoreboard, config.our_usernames),
        challenges=challenges,
    )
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


def _announce(challenges: ChallengePolicy) -> None:
    """Say up front whether a challenge filter is active.

    A filter that silently drops every challenge looks exactly like a
    server that has stopped sending them, so it should never be a
    surprise -- see `bot.matchmaking`.
    """
    if not challenges.filters_anything:
        return
    logger.info(
        "challenge filter active - allowed: %s | blocked: %s",
        ", ".join(sorted(challenges.allowed)) or "(anyone)",
        ", ".join(sorted(challenges.blocked)) or "(nobody)",
    )


def _announce_close_out(options: LaunchOptions) -> None:
    """Say which way the close-out was left, every run.

    Both readings of a quiet start are bad. On, a bot that turns into its
    own body the moment it is 1500 ahead looks like a crash rather than a
    win being collected. Off, the bot passes up leads it could have banked
    and there is nothing on screen to say it was asked to. See
    `game.closeout`.
    """
    if options.close_out:
        logger.info("close-out on - a lead over %d ends the match", DEATH_SWING)
    else:
        logger.info("close-out off - every match is played out to the last move")


def _status_reporter(window, scoreboard: Scoreboard, our_usernames: frozenset[str]):
    """What the terminal shows: one line per game. While a game runs its
    line sits at the bottom of the terminal and is rewritten in place on
    every turn (several concurrent games are several such lines); when it
    ends the line is logged for good with the outcome, our side first:

        2026-09-12 21:39:58,966 WIN      mibot: 2645   rivaluno: 2244

    A line per move instead meant a session of a few games was hundreds
    of lines of running scores, and the only ones anyone scrolled back
    for were the results. The live window still gets every turn:
    `SnakeBot` fires this hook for `your_turn` and `game_over` alike
    without knowing how anything is displayed. The raw protocol messages
    are at DEBUG -- see `client.websocket_client`.
    """
    from gui.status import format_game_progress, format_game_result

    def report(event: str, data: dict) -> None:
        game_id = data.get("game_id", "?")
        if event == Event.GAME_OVER:
            scoreboard.remove(game_id)
            logger.info("%s", format_game_result(data, our_usernames))
        else:
            scoreboard.update(game_id, format_game_progress(data, our_usernames))
        if window is not None:
            window.push(_board_update(event, data))

    return report


def _board_update(event: str, data: dict):
    from gui.live_window import BoardUpdate

    return BoardUpdate(event=event, data=data)


def _try_open_live_window():
    try:
        from gui.live_window import LiveGameWindow

        return LiveGameWindow()
    except Exception:
        logger.warning("GUI unavailable, running headless", exc_info=True)
        return None


if __name__ == "__main__":
    main()

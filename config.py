"""Runtime configuration for the bot."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

DEFAULT_SERVER_URI = "wss://server.codechallenge.net.ar/ws"

# Our own bot identities across accounts/tokens -- used to tell a win from
# everything else (see history.GameHistory). Overridable via `OUR_USERNAMES`
# in .env (comma-separated) so it doesn't need a code change to update.
DEFAULT_OUR_USERNAMES = ("mibot", "mibotdos")


@dataclass(frozen=True)
class BotConfig:
    token: str
    server_uri: str = DEFAULT_SERVER_URI
    our_usernames: frozenset[str] = field(default_factory=lambda: frozenset(DEFAULT_OUR_USERNAMES))

    @property
    def websocket_url(self) -> str:
        return f"{self.server_uri}?token={self.token}"

    @classmethod
    def load(cls, argv: list[str]) -> "BotConfig":
        """Resolve the bot token from a CLI arg, falling back to `BOT_TOKEN` in `.env`."""
        load_dotenv()
        token = argv[1] if len(argv) >= 2 else os.getenv("BOT_TOKEN")
        if not token:
            raise ValueError(
                "no auth token found: pass it as `python main.py <TOKEN>` "
                "or set BOT_TOKEN in a .env file"
            )
        return cls(token=token, our_usernames=_parse_usernames(os.getenv("OUR_USERNAMES")))


@dataclass(frozen=True)
class LaunchOptions:
    """What the home screen was asked for, on the way to `main._connect`.

    Separate from `BotConfig` because it is answers to questions, not
    settings read from the environment: nothing here has a `.env` key and
    nothing here survives the run. It lives in this module rather than in
    `gui` so that `main` and the window can both name the same type
    without importing each other, and so it can be tested without a
    display.
    """

    # Whether to open the live board window alongside the terminal.
    #
    # The only question left. There was a second -- whether to end a won
    # match by crashing on purpose -- and v7 answered it for good: a
    # crash ends nothing, pays the opponent nothing and wipes our own
    # score the first time (`game.crash`), so there is no setting of it
    # worth offering.
    show_live_window: bool = True


def _parse_usernames(raw: str | None) -> frozenset[str]:
    if not raw:
        return frozenset(DEFAULT_OUR_USERNAMES)
    names = {name.strip() for name in raw.split(",") if name.strip()}
    return frozenset(names) if names else frozenset(DEFAULT_OUR_USERNAMES)

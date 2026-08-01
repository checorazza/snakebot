"""Runtime configuration for the bot."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

DEFAULT_SERVER_URI = "wss://codechallenge-server.up.railway.app:443/ws"


@dataclass(frozen=True)
class BotConfig:
    token: str
    server_uri: str = DEFAULT_SERVER_URI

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
        return cls(token=token)

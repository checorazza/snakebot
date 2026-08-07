"""Per-game event/action log, written to `logs/game_<id>.log` on demand.

Same output format as the reference client, but kept as instance state
instead of a module-level global.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from pathlib import Path

logger = logging.getLogger(__name__)

LOGS_DIR = Path("logs")


class GameHistory:
    def __init__(self):
        self._entries: dict[str, list[str]] = defaultdict(list)

    def log_event(self, game_id: str, message: dict) -> None:
        self._entries[game_id].append("< " + json.dumps(message))

    def log_action(self, game_id: str, message: dict) -> None:
        self._entries[game_id].append("> " + json.dumps(message))

    def write(self, game_id: str) -> None:
        LOGS_DIR.mkdir(exist_ok=True)
        path = LOGS_DIR / f"game_{game_id}.log"
        try:
            with open(path, "w") as f:
                f.write("\n".join(self._entries.get(game_id, [])) + "\n")
            logger.info("saved %s", path)
        except OSError as e:
            logger.warning("could not write game log: %s", e)

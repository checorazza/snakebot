"""Per-game event/action log, written to `logs/game_<...>.log` on demand.

Same output format as the reference client, but kept as instance state
instead of a module-level global.
"""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from pathlib import Path

logger = logging.getLogger(__name__)

LOGS_DIR = Path("logs")
TRAINING_DATA_DIR = LOGS_DIR / "training data"

_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9_-]+")


class GameHistory:
    def __init__(self, our_usernames: frozenset[str] | None = None):
        self._entries: dict[str, list[str]] = defaultdict(list)
        # Our own bot identities across accounts/tokens (see config.py,
        # sourced from `OUR_USERNAMES` in .env) -- a game whose winner
        # isn't one of these (the opponent won, it tied, or it didn't
        # finish) is filed under TRAINING_DATA_DIR instead, separating
        # losses/non-wins out for later analysis from straightforward wins.
        self._our_usernames = our_usernames or frozenset()

    def log_event(self, game_id: str, message: dict) -> None:
        self._entries[game_id].append("< " + json.dumps(message))

    def log_action(self, game_id: str, message: dict) -> None:
        self._entries[game_id].append("> " + json.dumps(message))

    def write(
        self,
        game_id: str,
        player_1: str = "?",
        player_2: str = "?",
        winner: str | None = None,
    ) -> None:
        target_dir = LOGS_DIR if winner in self._our_usernames else TRAINING_DATA_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / _filename(game_id, player_1, player_2, winner)
        try:
            with open(path, "w") as f:
                f.write("\n".join(self._entries.get(game_id, [])) + "\n")
            logger.info("saved %s", path)
        except OSError as e:
            logger.warning("could not write game log: %s", e)


def clear_logs(logs_dir: Path = LOGS_DIR) -> int:
    """Delete every log file under `logs_dir`, including subdirectories
    like TRAINING_DATA_DIR -- the directories themselves are left in
    place. Returns how many files were actually removed; a file that
    can't be deleted (e.g. locked, permissions) is skipped rather than
    aborting the rest, same as `GameHistory.write`'s own error handling.
    """
    if not logs_dir.exists():
        return 0
    removed = 0
    for path in logs_dir.rglob("*"):
        if not path.is_file():
            continue
        try:
            path.unlink()
            removed += 1
        except OSError as e:
            logger.warning("could not delete log %s: %s", path, e)
    return removed


def _filename(game_id: str, player_1: str, player_2: str, winner: str | None) -> str:
    # The game_id suffix keeps rematches between the same two players (very
    # common) from overwriting each other's log.
    winner_part = _sanitize(winner) if winner else "unknown"
    return (
        f"game_{_sanitize(player_1)}_vs_{_sanitize(player_2)}"
        f"_winner-{winner_part}_{game_id[:8]}.log"
    )


def _sanitize(name: str) -> str:
    return _UNSAFE_FILENAME_CHARS.sub("_", name)[:40]

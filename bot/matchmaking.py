"""Who is allowed to challenge this bot.

The server offers no way to *decline* a challenge -- the only action in the
protocol is `accept_challenge` (see `client.protocol`). Filtering therefore
means staying silent: a challenge that doesn't pass is simply never
accepted, and the sender sees it time out rather than get refused.

Two lists, both read from `.env` and both optional:

* `CHALLENGE_ALLOWLIST` -- when set, *only* these opponents are accepted.
  Everyone else is ignored. Leave it empty to accept anyone.
* `CHALLENGE_BLOCKLIST` -- these are never accepted, even if the allowlist
  also names them. A veto beats a permission.

## Matching

The documentation's example payload identifies the challenger by email
(`{"opponent": "ana@x.com", ...}`) while in-game payloads name players by
username (`player_1: "mibot"`), and no logged match contains a
`challenge` event to settle which one arrives in practice --
`history.GameHistory` only starts recording at `your_turn`, once a game id
exists.

So matching is deliberately forgiving: comparison is case-insensitive, and
an address is also matched by the part before the `@`. A rule of `ana`
matches `ana@x.com` and vice versa.

If a rule still doesn't bite, the terminal is the place to look:
`bot.snake_bot` logs every challenge with the exact `opponent` string the
server sent, so the value to paste into `.env` is on screen.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

ALLOWLIST_ENV = "CHALLENGE_ALLOWLIST"
BLOCKLIST_ENV = "CHALLENGE_BLOCKLIST"


@dataclass(frozen=True)
class ChallengePolicy:
    """Decides whether a challenge is worth accepting.

    Both fields hold already-normalised name forms (see `parse_names`).
    The default -- both empty -- accepts everyone, which is what the bot
    did before this existed.
    """

    allowed: frozenset[str] = frozenset()
    blocked: frozenset[str] = frozenset()

    @property
    def filters_anything(self) -> bool:
        return bool(self.allowed or self.blocked)

    def accepts(self, opponent: str) -> bool:
        """Whether a challenge from `opponent` should be accepted."""
        forms = name_forms(opponent)
        if self.blocked & forms:
            return False
        return not self.allowed or bool(self.allowed & forms)

    def describe(self, opponent: str) -> str:
        """Why `opponent` was turned away -- for the log line, so a rule
        that isn't doing what its author expected is visible."""
        if self.blocked & name_forms(opponent):
            return f"on {BLOCKLIST_ENV}"
        return f"not on {ALLOWLIST_ENV}"

    @classmethod
    def from_env(cls) -> "ChallengePolicy":
        """Read both lists from the environment (and `.env`).

        Loads `.env` itself rather than relying on `config.BotConfig.load`
        having run first: `load_dotenv` is idempotent, and depending on
        call order for something that silently degrades to "accept
        everyone" is how a filter ends up quietly disabled.
        """
        load_dotenv()
        return cls(
            allowed=parse_names(os.getenv(ALLOWLIST_ENV)),
            blocked=parse_names(os.getenv(BLOCKLIST_ENV)),
        )


def parse_names(raw: str | None) -> frozenset[str]:
    """A comma-separated list of opponents, as matchable name forms."""
    if not raw:
        return frozenset()
    forms: set[str] = set()
    for entry in raw.split(","):
        forms |= name_forms(entry)
    return frozenset(forms)


def name_forms(name: str) -> frozenset[str]:
    """Every spelling one opponent might be matched by: the name itself,
    lowercased and trimmed, plus the local part if it looks like an
    address. Empty for a blank name, so a stray comma in the config can't
    turn into a rule that matches everything."""
    cleaned = name.strip().lower()
    if not cleaned:
        return frozenset()
    if "@" in cleaned:
        return frozenset({cleaned, cleaned.split("@", 1)[0]})
    return frozenset({cleaned})

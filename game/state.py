"""Typed view over a `your_turn` event's data payload."""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board, parse_size
from game.cube import CubeView, is_cube, planes, view_from_event_data
from game.sequence import FIRST_MULTIPLIER, wanted_from


@dataclass
class TurnState:
    game_id: str
    turn_token: str
    board: Board
    side: str
    score_1: int
    score_2: int
    remaining_moves: int = 0
    # Each side's score multiplier, as the payload states them. They start
    # at 1, climb a step per pickup taken, and never fall. The board does
    # not show them -- this is the only part of the position that has to be
    # read from the payload rather than seen.
    multiplier_1: int = FIRST_MULTIPLIER
    multiplier_2: int = FIRST_MULTIPLIER
    # How many turns the opponent is expected to keep stalling before the
    # edible digit -- the one fact about a game that has to be carried
    # between turns (`game.hesitation`). The payload doesn't say it;
    # `bot.tactics.TacticalStrategy` fills it in before deciding.
    their_delay: int = 0
    # How many times each side has already crashed. Not in the payload --
    # `game.crash.CrashLedger` counts them by watching heads -- and it has
    # to be known, because the first crash costs a whole score and the
    # rest cost 500. `bot.tactics` fills both in before anything reads them.
    crashed: int = 0
    their_crashed: int = 0
    # Turns of star invincibility left on each side (v10). Straight from
    # the payload, unlike the crash counts -- and load-bearing, because
    # an invincible snake is drawn with its case inverted and `game.snake`
    # cannot find its head without knowing.
    invincible: int = 0
    their_invincible: int = 0
    # The three visible planes of a v11 cube, None on a flat board. When it
    # is set, `board` is only our own level and `bot.cube_strategy` decides.
    cube: CubeView | None = None

    @property
    def wanted(self) -> int:
        """The digit that may be eaten -- the start of the run of five the
        board holds. Shared with the opponent: one cycle, not two."""
        return wanted_from(self.board)

    @property
    def multiplier(self) -> int:
        """Our own multiplier: every digit we eat pays this many times its
        face value."""
        return self.multiplier_1 if self.side == "A" else self.multiplier_2

    @property
    def their_multiplier(self) -> int:
        """Theirs. Worth knowing for the same reason their cycle is: a
        pickup they take makes every digit they win worth more."""
        return self.multiplier_2 if self.side == "A" else self.multiplier_1

    @property
    def my_score(self) -> int:
        return self.score_1 if self.side == "A" else self.score_2

    @property
    def their_score(self) -> int:
        return self.score_2 if self.side == "A" else self.score_1

    @property
    def lead(self) -> int:
        """Our score minus theirs: the number that decides the match, since
        v7 left nothing else that can end one early except a side falling
        past `game.crash.LOSS_FLOOR`."""
        return self.my_score - self.their_score

    @property
    def moves_left(self) -> int | None:
        """How many more moves we get: `remaining_moves` counts both
        sides' moves and we are about to make one of them. None when the
        payload didn't say (a hand-built state), meaning no horizon."""
        return (self.remaining_moves + 1) // 2 if self.remaining_moves > 0 else None

    @classmethod
    def from_event_data(cls, data: dict) -> "TurnState":
        side = data.get("side", "")
        return cls(
            game_id=data["game_id"],
            turn_token=data["turn_token"],
            board=board_from_event_data(data),
            side=side,
            score_1=data.get("score_1", 0),
            score_2=data.get("score_2", 0),
            remaining_moves=data.get("remaining_moves", 0),
            multiplier_1=_multiplier(data, "multiplier_1"),
            multiplier_2=_multiplier(data, "multiplier_2"),
            invincible=_turns_left(data, "invincible_1", "invincible_2", side),
            their_invincible=_turns_left(data, "invincible_2", "invincible_1", side),
            cube=view_from_event_data(data),
        )


def _turns_left(data: dict, ours: str, theirs: str, side: str) -> int:
    """One side's invincibility counter, defaulting to 0 for the payloads
    that predate the rule -- every logged match so far -- so replaying one
    still works."""
    value = data.get(ours if side == "A" else theirs, 0)
    return value if isinstance(value, int) and value > 0 else 0


def _multiplier(data: dict, key: str) -> int:
    """One side's multiplier, defaulting to 1 for the payloads that predate
    the rule -- every logged match so far -- so replaying them still works."""
    value = data.get(key, FIRST_MULTIPLIER)
    return value if isinstance(value, int) and value >= 1 else FIRST_MULTIPLIER


def board_from_event_data(data: dict) -> Board:
    """The board a `your_turn`/`game_over` payload describes.

    The single way to build one from a payload, so nothing has to
    remember to pass the declared size along -- `gui` renders boards from
    the same payloads and would otherwise lose the padding that size
    buys (see `game.board`). A v11 payload has three; this is our level.
    """
    if is_cube(data):
        return planes(data)["board_z"]
    return Board.parse(data.get("board", ""), _declared_size(data))


def _declared_size(data: dict) -> tuple[int, int] | None:
    """The board's shape as the payload states it, if it states it.

    `board_size` ("15x18") is the current field. Earlier payloads carried
    the same thing as separate `rows`/`cols` integers instead, and every
    match in `logs/` is in that older shape -- replaying one has to keep
    working, so both are read. Neither is required: without them the board
    string still describes its own dimensions, just without the padding
    safety net (see `game.board`).
    """
    return parse_size(data.get("board_size")) or _legacy_size(data)


def _legacy_size(data: dict) -> tuple[int, int] | None:
    rows, cols = data.get("rows"), data.get("cols")
    if isinstance(rows, int) and isinstance(cols, int) and rows > 0 and cols > 0:
        return rows, cols
    return None

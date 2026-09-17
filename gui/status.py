"""One-line status strings built from `your_turn`/`game_over` payloads.

`format_status` is the per-turn line the live and replay windows show
above the board. `format_game_progress` and `format_game_result` are the
terminal's (see `main._status_reporter`): the same columns for a game
in progress and for a finished one, with our own side listed first so a
column of results reads the same way whichever seat the server dealt
us. All of them stay ASCII: a Windows terminal on cp1252 renders
anything else as a replacement character.
"""
from __future__ import annotations

from client.protocol import Event

# Width of the outcome column: `ABORTED` is the longest label.
OUTCOME_WIDTH = 7


def format_status(event: str, data: dict) -> str:
    player_1 = data.get("player_1", "?")
    player_2 = data.get("player_2", "?")
    first = f"{player_1}: {data.get('score_1', 0)}{_multiplier(data, 'multiplier_1')}"
    second = f"{player_2}: {data.get('score_2', 0)}{_multiplier(data, 'multiplier_2')}"

    if event == Event.GAME_OVER:
        winner = data.get("winner", "?")
        return f"GAME OVER - winner: {winner}  |  {first}   {second}"

    remaining = data.get("remaining_moves", "?")
    return f"{first}   {second}   (moves left: {remaining})"


def _multiplier(data: dict, key: str) -> str:
    """` (x3)` once a side has taken a pickup, and nothing at all while it
    is still on x1.

    Worth showing because it is the only part of the position that isn't
    on the board: two equal scores mean something quite different when one
    side is on x4. Shown only above x1 so the ordinary line stays the
    width it was, and so a pre-v4 log replays looking exactly as before.
    """
    value = data.get(key, 1)
    return f" (x{value})" if isinstance(value, int) and value > 1 else ""


def format_game_progress(data: dict, our_usernames: frozenset[str] = frozenset()) -> str:
    """`         mibotdos: 2   Vibora: 3   (moves left: 295)` -- the
    outcome column left blank until there is one."""
    sides = _sides_ours_first(data, our_usernames)
    remaining = data.get("remaining_moves", "?")
    return f"{'':{OUTCOME_WIDTH}}  {_scores(sides)}   (moves left: {remaining})"


def format_game_result(data: dict, our_usernames: frozenset[str] = frozenset()) -> str:
    """`WIN      mibotdos: 1003   Vibora: -498` -- outcome, us, them."""
    sides = _sides_ours_first(data, our_usernames)
    outcome = _outcome(data.get("winner"), them=sides[1][0], our_usernames=our_usernames)
    return f"{outcome:<{OUTCOME_WIDTH}}  {_scores(sides)}"


def _sides_ours_first(data: dict, our_usernames: frozenset[str]) -> tuple[tuple, tuple]:
    sides = [
        (data.get("player_1", "?"), data.get("score_1", 0)),
        (data.get("player_2", "?"), data.get("score_2", 0)),
    ]
    # Swap only when we're unmistakably the second seat: a game between
    # two of our own accounts, or one where neither name is ours (an
    # unconfigured `OUR_USERNAMES`), keeps the server's order.
    if sides[1][0] in our_usernames and sides[0][0] not in our_usernames:
        sides.reverse()
    return sides[0], sides[1]


def _scores(sides: tuple[tuple, tuple]) -> str:
    (us, our_score), (them, their_score) = sides
    return f"{us}: {our_score}   {them}: {their_score}"


def _outcome(winner, them: str, our_usernames: frozenset[str]) -> str:
    """Same three-way split as `history.GameHistory._target_dir`, plus a
    LOSS/TIE distinction it doesn't need: no winner means the game never
    finished, and the server reports a draw as the winner named "tie".
    """
    if not winner:
        return "ABORTED"
    if winner in our_usernames:
        return "WIN"
    if winner == them:
        return "LOSS"
    return str(winner).upper()

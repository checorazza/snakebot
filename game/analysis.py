"""A tactical read of the current turn: not a move, just what *kind* of
situation this is (danger, an opening, a food race, a crowded board) --
see `bot.tactics.StrategySelector`, which picks a `Strategy` from this
without doing any board-walking itself.

The fields below are deliberately the ones a selector needs to branch on,
not a dump of everything computable from the board. If a future strategy
needs a distinction this doesn't capture (e.g. "the food is reachable and
winnable, but eating it would strand me" -- currently folded into
`food_opportunity_score` rather than broken out), add a field for it here
rather than recomputing board state inside `bot.tactics`.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board
from game.direction import Direction, step
from game.safety import SafetyContext
from game.simulate import deepest_survivable
from game.snake import Snake
from game.state import TurnState

DEFAULT_SURVIVAL_DEPTH = 5

# best_survival at or below this (out of DEFAULT_SURVIVAL_DEPTH) means even
# our safest move barely holds up -- not just "risky eventually" but urgent.
IMMEDIATE_DANGER_SURVIVAL_THRESHOLD = 1

# Below this many reachable cells, treat a snake's own space as critically
# tight regardless of body length -- used for both `i_am_trappable` and
# `opponent_trappable`.
CRITICAL_SPACE_CELLS = 12

# Board counts as "crowded" once our own reachable space drops under this
# fraction of the board's remaining free cells.
CROWDED_SPACE_RATIO = 0.35

# Flat bonus added to food_opportunity_score when the food race is
# winnable, on top of the proximity component.
FOOD_RACE_BONUS = 0.2


@dataclass
class GameAnalysis:
    immediate_danger: bool
    i_am_trappable: bool

    opponent_trappable: bool
    attack_opportunity_score: float

    can_reach_food: bool
    food_race_winnable: bool
    food_opportunity_score: float

    my_reachable_space: int
    opponent_reachable_space: int

    board_crowded: bool


def analyze(state: TurnState, *, survival_depth: int = DEFAULT_SURVIVAL_DEPTH) -> GameAnalysis:
    context = SafetyContext.for_turn(state)
    if context is None:
        return _no_snake_analysis()

    board, me, opponent, blocked = context.board, context.me, context.opponent, context.blocked
    safe = context.safe_moves

    my_reachable_space = _reachable_space(board, me, opponent)
    opponent_reachable_space = _reachable_space(board, opponent, me) if opponent else 0
    board_crowded = _is_crowded(board, blocked, my_reachable_space)

    if not safe:
        # No legal move at all -- as urgent and as trapped as it gets, but
        # still worth reporting real space/crowding numbers for logging.
        return _trapped_analysis(opponent, my_reachable_space, opponent_reachable_space, board_crowded)

    return _safe_analysis(
        board,
        me,
        opponent,
        blocked,
        safe,
        survival_depth,
        my_reachable_space,
        opponent_reachable_space,
        board_crowded,
    )


def _is_crowded(board: Board, blocked: frozenset[tuple[int, int]], my_reachable_space: int) -> bool:
    total_free = board.height * board.width - len(blocked)
    return total_free > 0 and my_reachable_space / total_free < CROWDED_SPACE_RATIO


def _is_opponent_trappable(opponent: Snake | None, opponent_reachable_space: int) -> bool:
    return opponent is not None and opponent_reachable_space < CRITICAL_SPACE_CELLS


def _trapped_analysis(
    opponent: Snake | None,
    my_reachable_space: int,
    opponent_reachable_space: int,
    board_crowded: bool,
) -> GameAnalysis:
    return GameAnalysis(
        immediate_danger=True,
        i_am_trappable=True,
        opponent_trappable=_is_opponent_trappable(opponent, opponent_reachable_space),
        attack_opportunity_score=0.0,
        can_reach_food=False,
        food_race_winnable=False,
        food_opportunity_score=0.0,
        my_reachable_space=my_reachable_space,
        opponent_reachable_space=opponent_reachable_space,
        board_crowded=board_crowded,
    )


def _safe_analysis(
    board: Board,
    me: Snake,
    opponent: Snake | None,
    blocked: frozenset[tuple[int, int]],
    safe: list[Direction],
    survival_depth: int,
    my_reachable_space: int,
    opponent_reachable_space: int,
    board_crowded: bool,
) -> GameAnalysis:
    survival = {
        d: 1 + deepest_survivable(board, step(me.head, d), blocked, survival_depth - 1) for d in safe
    }
    best_survival = max(survival.values())

    immediate_danger = best_survival <= IMMEDIATE_DANGER_SURVIVAL_THRESHOLD
    i_am_trappable = best_survival < survival_depth or my_reachable_space < CRITICAL_SPACE_CELLS
    opponent_trappable = _is_opponent_trappable(opponent, opponent_reachable_space)

    attack_opportunity_score = _attack_opportunity_score(
        board, me, opponent, safe, opponent_reachable_space
    )
    can_reach_food, food_race_winnable, food_opportunity_score = _food_scores(
        board, me, opponent, blocked
    )

    return GameAnalysis(
        immediate_danger=immediate_danger,
        i_am_trappable=i_am_trappable,
        opponent_trappable=opponent_trappable,
        attack_opportunity_score=attack_opportunity_score,
        can_reach_food=can_reach_food,
        food_race_winnable=food_race_winnable,
        food_opportunity_score=food_opportunity_score,
        my_reachable_space=my_reachable_space,
        opponent_reachable_space=opponent_reachable_space,
        board_crowded=board_crowded,
    )


def _reachable_space(board: Board, snake: Snake, other: Snake | None) -> int:
    """How much room `snake` has from where it currently is -- its own
    body (minus its own head, which it already occupies) plus `other`'s
    body block the search."""
    other_occupied = other.occupied if other else frozenset()
    blocked = (snake.occupied - {snake.head}) | other_occupied
    return board.reachable_area(snake.head, blocked)


def _attack_opportunity_score(
    board: Board,
    me: Snake,
    opponent: Snake | None,
    safe: list[Direction],
    opponent_reachable_space: int,
) -> float:
    """How much of the opponent's current space our *best* available move
    would cut off, as a 0-1 fraction. 0 if there's no opponent or they
    have no space to lose in the first place."""
    if opponent is None or opponent_reachable_space <= 0:
        return 0.0

    opponent_base_blocked = (opponent.occupied - {opponent.head}) | me.occupied
    best_remaining = min(
        board.reachable_area(opponent.head, opponent_base_blocked | {step(me.head, d)}) for d in safe
    )
    reduction = 1 - (best_remaining / opponent_reachable_space)
    return max(0.0, min(1.0, reduction))


def _food_scores(
    board: Board, me: Snake, opponent: Snake | None, blocked: frozenset[tuple[int, int]]
) -> tuple[bool, bool, float]:
    """(can_reach_food, food_race_winnable, food_opportunity_score).

    Scored on the closest food we'd actually get to *first*, not simply
    the closest one. Reporting the nearest food's race made
    `bot.tactics.StrategySelector` abandon food entirely whenever the
    opponent happened to be nearer to one piece -- even with two others
    sitting uncontested -- which cost 34% of the turns in the logged
    full-length losses. There's a second piece of food on the board
    whenever the first is contested; the useful question is whether any
    of them is winnable.
    """
    reachable, my_distances = _reachable_food(board, me, blocked)
    if not reachable:
        # Covers both "no food on the board at all" and "food exists but
        # none of it is reachable" -- both report the same all-zero result.
        return False, False, 0.0

    winnable = _winnable_food(board, opponent, blocked, reachable, my_distances)
    target = min(winnable or reachable, key=lambda pos: my_distances[pos])
    score = _food_opportunity_score(board, my_distances[target], bool(winnable))
    return True, bool(winnable), score


def _reachable_food(
    board: Board, me: Snake, blocked: frozenset[tuple[int, int]]
) -> tuple[list[tuple[int, int]], dict[tuple[int, int], int]]:
    my_distances = board.distances_from(me.head, blocked)
    reachable = [pos for pos in board.food_positions() if pos in my_distances]
    return reachable, my_distances


def _winnable_food(
    board: Board,
    opponent: Snake | None,
    blocked: frozenset[tuple[int, int]],
    reachable: list[tuple[int, int]],
    my_distances: dict[tuple[int, int], int],
) -> list[tuple[int, int]]:
    """The reachable food we'd get to strictly before the opponent."""
    if opponent is None:
        return list(reachable)
    their_distances = board.distances_from(opponent.head, blocked)
    return [
        pos for pos in reachable if my_distances[pos] < their_distances.get(pos, float("inf"))
    ]


def _food_opportunity_score(board: Board, nearest_distance: int, race_winnable: bool) -> float:
    board_span = board.height + board.width
    proximity = max(0.0, 1 - nearest_distance / board_span) if board_span else 0.0
    score = proximity + (FOOD_RACE_BONUS if race_winnable else 0.0)
    return max(0.0, min(1.0, score))


def _no_snake_analysis() -> GameAnalysis:
    return GameAnalysis(
        immediate_danger=False,
        i_am_trappable=False,
        opponent_trappable=False,
        attack_opportunity_score=0.0,
        can_reach_food=False,
        food_race_winnable=False,
        food_opportunity_score=0.0,
        my_reachable_space=0,
        opponent_reachable_space=0,
        board_crowded=False,
    )

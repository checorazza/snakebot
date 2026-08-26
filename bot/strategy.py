"""Move-selection strategies for the Snake bot.

Swap the strategy passed into `SnakeBot` to change how it plays without
touching any protocol/event-handling code.
"""
from __future__ import annotations

import random
from abc import ABC, abstractmethod

from game.board import Board
from game.direction import Direction, step
from game.montecarlo import Outcome, approximate_body_order, simulate_rollout
from game.safety import SafetyContext
from game.simulate import deepest_survivable
from game.state import TurnState
from game.trap import is_trap

MIN_LOOKAHEAD_DEPTH = 3
MAX_LOOKAHEAD_DEPTH = 8
DEFAULT_LOOKAHEAD_DEPTH = 5

DEFAULT_MONTE_CARLO_MAX_DEPTH = 20
DEFAULT_MONTE_CARLO_SIMULATIONS_PER_MOVE = 100

_OUTCOME_SCORE = {Outcome.WIN: 1.0, Outcome.SURVIVED: 0.5, Outcome.DRAW: 0.25, Outcome.LOSS: 0.0}

# How much a food-seeking move is allowed to detour for territory it would
# own outright (reach before the opponent does). Tuned in offline matches:
# 0 is pure beeline, 0.3 is the best of {0, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35,
# 0.45, 0.6} against every strategy in this file, and past ~0.45 the snake
# starts posturing for space instead of eating and loses on points.
TERRITORY_WEIGHT = 0.3

_UNREACHABLE = float("inf")


class Strategy(ABC):
    @abstractmethod
    def choose_direction(self, state: TurnState) -> Direction:
        """Return the direction to move for the given turn state."""


class RandomStrategy(Strategy):
    """Naive baseline: picks a uniformly random direction, dead legal or not.

    Logged matches showed this loses almost every game by reversing
    straight into its own body. Kept around as a baseline for comparison,
    not used by default -- see `GreedyStrategy`.
    """

    def choose_direction(self, state: TurnState) -> Direction:
        return random.choice(list(Direction))


class GreedyStrategy(Strategy):
    """Avoids instant death and dead ends; otherwise races for food.

    Comparing logged matches to what this strategy would have played
    showed it losing full-length (150-turn) games purely on points -- one
    game, it ate 17 food to the opponent's 25, which tracks almost exactly
    with the final score gap (each food is worth ~100 points). Its target
    selection was straight-line (Manhattan) distance to the nearest food,
    which can pick a food that's actually farther by the real path (walls
    or a body in the way), or one the opponent is clearly closer to and
    will get first. This version ranks the four directions by:

    1. Does it immediately crash into a wall, our own body, or the
       opponent's snake? Excluded, unless every direction does.
    2. Does it flood-fill into a pocket smaller than our own snake (i.e.
       we can't safely coil into it)? Excluded, unless every safe
       direction does -- in which case the roomiest one wins, ignoring
       food, since surviving matters more than eating when this cramped.
    3. Among what's left, which gets closest (by true shortest-path
       distance, not straight-line) to the best food target: the nearest
       food we'd reach strictly before the opponent, if any; otherwise
       just the nearest food we can reach at all.
    """

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        roomy = _roomy_moves(context, min_area=len(context.me.occupied))
        if not roomy:
            # every safe move squeezes into a pocket we might not fit back
            # out of -- take whichever leaves the most room, not the food
            return _roomiest(context, context.safe_moves)

        return _food_seeking_move(context, roomy)


class TrapDetectionStrategy(Strategy):
    """Avoids instant death and any fully-enclosed pocket; otherwise races for food.

    GreedyStrategy's dead-end check only rules out a pocket that's smaller
    than the snake's own body -- it says nothing about a pocket that's
    plenty big but already walled off from the rest of the board (see
    `game.trap`). This strategy uses that stricter, size-independent
    check instead. Ranks the four directions by:

    1. Does it immediately crash into a wall, our own body, or the
       opponent's snake? Excluded, unless every direction does.
    2. Does it lead into a pocket cut off from the rest of the open
       board right now -- regardless of how big that pocket is? Excluded,
       unless every safe direction does, in which case the one leaving
       the most room wins, ignoring food.
    3. Among what's left, which gets closest (by true shortest-path
       distance) to the best food target: the nearest food we'd reach
       strictly before the opponent, if any; otherwise just the nearest
       food we can reach at all.
    """

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        open_directions = _open_moves(context)
        if not open_directions:
            # every safe move walls us into a sealed pocket -- take
            # whichever leaves the most room, not the food
            return _roomiest(context, context.safe_moves)

        return _food_seeking_move(context, open_directions)


class LookaheadStrategy(Strategy):
    """Avoids instant death and simulates several turns ahead to avoid
    moves that run out of room before then; otherwise races for food.

    GreedyStrategy and TrapDetectionStrategy both judge a move from a
    single frozen snapshot of the board -- how many cells are reachable,
    or whether they're cut off from the rest of the board -- without ever
    simulating the act of actually moving through them. That misses a
    real failure mode: a region can be spacious and fully connected to
    the rest of the board by every static measure, yet still be a maze
    narrow enough that a snake moving through it runs into its own
    just-placed body within a few turns, well before reaching the way
    out. This strategy instead simulates candidate move sequences
    `depth` turns ahead (3-8; see `game.simulate`) and ranks the four
    directions by:

    1. Does it immediately crash into a wall, our own body, or the
       opponent's snake? Excluded, unless every direction does.
    2. Simulating every possible continuation up to `depth` turns ahead
       (both snakes' bodies frozen in place, since the board doesn't
       reveal tail order or the opponent's next move), how many turns can
       we guarantee to keep moving for? Only the direction(s) tied for
       the longest survive -- unless every safe direction dies before
       `depth`, in which case the one lasting longest wins, ignoring food.
    3. Among what's left, which gets closest (by true shortest-path
       distance) to the best food target: the nearest food we'd reach
       strictly before the opponent, if any; otherwise just the nearest
       food we can reach at all.
    """

    def __init__(self, depth: int = DEFAULT_LOOKAHEAD_DEPTH):
        if not MIN_LOOKAHEAD_DEPTH <= depth <= MAX_LOOKAHEAD_DEPTH:
            raise ValueError(
                f"depth must be between {MIN_LOOKAHEAD_DEPTH} and {MAX_LOOKAHEAD_DEPTH}, got {depth}"
            )
        self._depth = depth

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        candidates, best_survival = _best_survival_moves(context, self._depth)
        if best_survival < self._depth:
            # every safe move runs out of room somewhere within the
            # lookahead horizon -- take whichever lasts longest, not the food
            return candidates[0]

        return _food_seeking_move(context, candidates)


class MonteCarloStrategy(Strategy):
    """Evaluates each candidate first move by simulating many random full
    games forward and seeing how they tend to turn out (see `game.montecarlo`).

    Every other strategy here judges a move analytically -- reachable
    area, enclosure, guaranteed survival -- against a single board
    snapshot. This one instead plays the game out: for each immediately
    safe direction, it runs `simulations_per_move` (default 100) random
    rollouts up to `max_depth` turns (default 20), stopping each one the
    moment it's decided (we win, we die, or both die at once), and scores
    the direction by how those rollouts went (win=1, survived the whole
    horizon=0.5, mutual death=0.25, loss=0). It then plays whichever
    direction scored best. Both snakes move randomly-but-safely after the
    first turn, and the opponent's moves are random throughout -- we have
    no way to know their real strategy, so this samples plausible outcomes
    rather than predicting an exact one.
    """

    def __init__(
        self,
        max_depth: int = DEFAULT_MONTE_CARLO_MAX_DEPTH,
        simulations_per_move: int = DEFAULT_MONTE_CARLO_SIMULATIONS_PER_MOVE,
        rng: random.Random | None = None,
    ):
        if max_depth < 1:
            raise ValueError(f"max_depth must be at least 1, got {max_depth}")
        if simulations_per_move < 1:
            raise ValueError(f"simulations_per_move must be at least 1, got {simulations_per_move}")
        self._max_depth = max_depth
        self._simulations_per_move = simulations_per_move
        self._rng = rng or random.Random()

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None:
            return random.choice(list(Direction))

        board, me, opponent = context.board, context.me, context.opponent

        safe = context.safe_moves
        if not safe:
            return random.choice(list(Direction))  # nothing survives this turn either way

        my_body = approximate_body_order(me.head, me.occupied)
        opp_body = approximate_body_order(opponent.head, opponent.occupied) if opponent else None
        food = frozenset(board.food_positions())

        def score(direction: Direction) -> float:
            outcomes = (
                simulate_rollout(
                    board,
                    list(my_body),
                    list(opp_body) if opp_body is not None else None,
                    food,
                    direction,
                    self._max_depth,
                    self._rng,
                )
                for _ in range(self._simulations_per_move)
            )
            return sum(_OUTCOME_SCORE[outcome] for outcome in outcomes) / self._simulations_per_move

        return max(safe, key=score)


def _roomy_moves(context: SafetyContext, min_area: int) -> list[Direction]:
    """Safe moves that don't lead into a pocket smaller than `min_area`
    (typically our own body length) -- shared by `GreedyStrategy`."""
    return [
        d
        for d in context.safe_moves
        if context.board.reachable_area(step(context.me.head, d), context.blocked) >= min_area
    ]


def _open_moves(context: SafetyContext) -> list[Direction]:
    """Safe moves that don't lead into a pocket cut off from the rest of
    the board, regardless of its size -- shared by `TrapDetectionStrategy`."""
    board, me, blocked = context.board, context.me, context.blocked
    return [d for d in context.safe_moves if not is_trap(board, step(me.head, d), blocked)]


def _best_survival_moves(context: SafetyContext, depth: int) -> tuple[list[Direction], int]:
    """The safe moves tied for surviving the longest (up to `depth` turns
    ahead), and that best survival length -- shared by `LookaheadStrategy`."""
    board, me, blocked = context.board, context.me, context.blocked
    survival = {
        d: 1 + deepest_survivable(board, step(me.head, d), blocked, depth - 1)
        for d in context.safe_moves
    }
    best = max(survival.values())
    return [d for d in context.safe_moves if survival[d] == best], best


def _roomiest(context: SafetyContext, candidates: list[Direction]) -> Direction:
    """Whichever of `candidates` leaves the most reachable space -- the
    fallback every strategy below reaches for once it has decided food
    isn't worth chasing (or nothing else survived filtering).

    Space is measured with the opponent's next-move cells treated as
    walls (`SafetyContext.space_after`), then broken ties on the raw
    count: a corridor that only *looks* roomy until the opponent steps
    into its mouth is the trap that ended most of the logged losses.
    """
    return max(candidates, key=lambda d: _room(context, d))


def _room(context: SafetyContext, direction: Direction) -> tuple[int, int]:
    """(space left once the opponent has had their move, space left if
    they don't take any of it) -- the second entry only ever separates
    moves the first one calls equal."""
    return context.space_after(direction), context.space_after(direction, contested=False)


def _food_seeking_move(context: SafetyContext, candidates: list[Direction]) -> Direction:
    """Shared tail end of `GreedyStrategy`/`TrapDetectionStrategy`/
    `LookaheadStrategy`: among `candidates` (each already past that
    strategy's own extra safety filter), head for the best food target if
    there is one, else fall back to the roomiest of `candidates`.

    Which candidate actually gets closest used to be straight-line
    (Manhattan) distance, which happily walks into a wall or a body that
    the real path has to go around. It's now the true shortest path (see
    `_Approach`), so the same target selection `_best_food_target`
    already reasoned about is the one the move actually pursues.
    """
    board, me, opponent, blocked = context.board, context.me, context.opponent, context.blocked
    target = _best_food_target(board, me.head, opponent.head if opponent else None, blocked)
    if target is None:
        return _roomiest(context, candidates)
    return min(candidates, key=_Approach(context, target).cost)


class _Approach:
    """Ranks candidate moves for one food target: shortest real path
    wins, minus a small credit for the territory that move would own --
    the cells it reaches before the opponent could.

    The path is measured with the opponent's next-move cells treated as
    walls, falling back to the plain distance for candidates that only
    reach the target through one of them, so a contested route is taken
    only when it's the sole route. The territory credit is what keeps the
    snake from committing to a beeline through the opponent's half of the
    board for one piece of food and arriving with nowhere to go next.
    """

    def __init__(self, context: SafetyContext, target: tuple[int, int]):
        board, blocked = context.board, context.blocked
        self._context = context
        self._span = board.height + board.width
        self._cells = max(board.height * board.width, 1)
        self._steps = board.distances_from(target, blocked | context.contested)
        self._open_steps = board.distances_from(target, blocked)
        self._opponent_steps = (
            board.distances_from(context.opponent.head, blocked) if context.opponent else {}
        )

    def cost(self, direction: Direction) -> float:
        head = step(self._context.me.head, direction)
        steps = self._steps.get(head, self._open_steps.get(head, self._span * 2))
        return steps / self._span - TERRITORY_WEIGHT * self._territory(head) / self._cells

    def _territory(self, head: tuple[int, int]) -> int:
        """Cells we'd reach strictly sooner than the opponent from `head`."""
        if not self._opponent_steps:
            return 0
        mine = self._context.board.distances_from(head, self._context.blocked)
        return sum(
            1
            for cell, steps in mine.items()
            if steps < self._opponent_steps.get(cell, _UNREACHABLE)
        )


def _best_food_target(
    board: Board,
    head: tuple[int, int],
    opponent_head: tuple[int, int] | None,
    blocked: frozenset[tuple[int, int]],
) -> tuple[int, int] | None:
    """The food worth heading for: among food we'd reach before the
    opponent (if any is winnable; otherwise any food we can reach at all),
    the one that's cheapest to reach *and* leaves the shortest hop to a
    second food -- so eating doesn't strand us far from the next one. None
    if no food is reachable (or none exists).

    Comparing real logged losses to plausible fixes (deeper lookahead --
    plain, and tiebreak-only; several territory/space-control heuristics;
    a Monte Carlo variant scored by food gained; a more realistic
    tail-shrinking survival model) in 300-600 simulated head-to-head
    matches each showed no improvement, or made things measurably worse:
    the extra caution or space-seeking traded away food efficiency for
    survival margin the game doesn't reward as heavily, and "realistic"
    tail-shrinking turned out to be *overconfident* instead, since it
    assumes no food gets eaten along the simulated path -- food-seeking
    being the whole point. The one refinement that held up was weighting
    the second hop the same as the first below, instead of half: ~47% vs
    ~44% wins over 600 matches, the rest ties.
    """
    food = board.food_positions()
    if not food:
        return None

    reachable_food, my_distances = _reachable_food(board, head, blocked, food)
    if not reachable_food:
        return None

    pool = _winnable_pool(board, opponent_head, blocked, reachable_food, my_distances)

    if _single_candidate(pool, food):
        return min(pool, key=lambda pos: my_distances[pos])

    return min(pool, key=lambda candidate: _chain_cost(candidate, food, my_distances))


def _reachable_food(
    board: Board,
    head: tuple[int, int],
    blocked: frozenset[tuple[int, int]],
    food: list[tuple[int, int]],
) -> tuple[list[tuple[int, int]], dict[tuple[int, int], int]]:
    my_distances = board.distances_from(head, blocked)
    reachable = [pos for pos in food if pos in my_distances]
    return reachable, my_distances


def _winnable_pool(
    board: Board,
    opponent_head: tuple[int, int] | None,
    blocked: frozenset[tuple[int, int]],
    reachable_food: list[tuple[int, int]],
    my_distances: dict[tuple[int, int], int],
) -> list[tuple[int, int]]:
    """`reachable_food` narrowed to the food we'd reach strictly before
    the opponent, if any is winnable that way -- otherwise all of it."""
    if opponent_head is None:
        return reachable_food

    their_distances = board.distances_from(opponent_head, blocked)
    winnable = [
        pos for pos in reachable_food if my_distances[pos] < their_distances.get(pos, float("inf"))
    ]
    return winnable or reachable_food


def _single_candidate(pool: list[tuple[int, int]], food: list[tuple[int, int]]) -> bool:
    return len(pool) == 1 or len(food) == 1


def _chain_cost(
    candidate: tuple[int, int],
    food: list[tuple[int, int]],
    my_distances: dict[tuple[int, int], int],
) -> float:
    second_leg = min(_manhattan(candidate, other) for other in food if other != candidate)
    return my_distances[candidate] + second_leg


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

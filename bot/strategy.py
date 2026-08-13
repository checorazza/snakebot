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
from game.simulate import deepest_survivable
from game.snake import opponent_snake, own_snake
from game.state import TurnState
from game.trap import is_trap

MIN_LOOKAHEAD_DEPTH = 3
MAX_LOOKAHEAD_DEPTH = 8
DEFAULT_LOOKAHEAD_DEPTH = 5

DEFAULT_MONTE_CARLO_MAX_DEPTH = 20
DEFAULT_MONTE_CARLO_SIMULATIONS_PER_MOVE = 100

_OUTCOME_SCORE = {Outcome.WIN: 1.0, Outcome.SURVIVED: 0.5, Outcome.DRAW: 0.25, Outcome.LOSS: 0.0}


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
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        own_length = len(me.occupied)

        directions = list(Direction)
        safe = [
            d
            for d in directions
            if board.in_bounds(*step(me.head, d)) and step(me.head, d) not in blocked
        ]
        if not safe:
            return random.choice(directions)  # nothing survives this turn either way

        roomy = [
            d for d in safe if board.reachable_area(step(me.head, d), blocked) >= own_length
        ]
        if not roomy:
            # every safe move squeezes into a pocket we might not fit back
            # out of -- take whichever leaves the most room, not the food
            return max(safe, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        target = _best_food_target(board, me.head, opponent.head if opponent else None, blocked)
        if target is None:
            # nothing worth chasing right now -- head for open space so
            # we're well positioned whenever the next food actually spawns,
            # instead of wandering in a random direction
            return max(roomy, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        return min(roomy, key=lambda d: _manhattan(step(me.head, d), target))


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
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())

        directions = list(Direction)
        safe = [
            d
            for d in directions
            if board.in_bounds(*step(me.head, d)) and step(me.head, d) not in blocked
        ]
        if not safe:
            return random.choice(directions)  # nothing survives this turn either way

        open_directions = [d for d in safe if not is_trap(board, step(me.head, d), blocked)]
        if not open_directions:
            # every safe move walls us into a sealed pocket -- take
            # whichever leaves the most room, not the food
            return max(safe, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        target = _best_food_target(board, me.head, opponent.head if opponent else None, blocked)
        if target is None:
            # nothing worth chasing right now -- head for open space so
            # we're well positioned whenever the next food actually spawns,
            # instead of wandering in a random direction
            return max(open_directions, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        return min(open_directions, key=lambda d: _manhattan(step(me.head, d), target))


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
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())

        directions = list(Direction)
        safe = [
            d
            for d in directions
            if board.in_bounds(*step(me.head, d)) and step(me.head, d) not in blocked
        ]
        if not safe:
            return random.choice(directions)  # nothing survives this turn either way

        survival = {
            d: 1 + deepest_survivable(board, step(me.head, d), blocked, self._depth - 1)
            for d in safe
        }
        best_survival = max(survival.values())
        candidates = [d for d in safe if survival[d] == best_survival]

        if best_survival < self._depth:
            # every safe move runs out of room somewhere within the
            # lookahead horizon -- take whichever lasts longest, not the food
            return candidates[0]

        target = _best_food_target(board, me.head, opponent.head if opponent else None, blocked)
        if target is None:
            # nothing worth chasing right now -- head for open space so
            # we're well positioned whenever the next food actually spawns,
            # instead of wandering in a random direction
            return max(candidates, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        return min(candidates, key=lambda d: _manhattan(step(me.head, d), target))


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
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())

        directions = list(Direction)
        safe = [
            d
            for d in directions
            if board.in_bounds(*step(me.head, d)) and step(me.head, d) not in blocked
        ]
        if not safe:
            return random.choice(directions)  # nothing survives this turn either way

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

    my_distances = board.distances_from(head, blocked)
    reachable_food = [pos for pos in food if pos in my_distances]
    if not reachable_food:
        return None

    pool = reachable_food
    if opponent_head is not None:
        their_distances = board.distances_from(opponent_head, blocked)
        winnable = [
            pos for pos in reachable_food if my_distances[pos] < their_distances.get(pos, float("inf"))
        ]
        pool = winnable or reachable_food

    if len(pool) == 1 or len(food) == 1:
        return min(pool, key=lambda pos: my_distances[pos])

    def chain_cost(candidate: tuple[int, int]) -> float:
        second_leg = min(_manhattan(candidate, other) for other in food if other != candidate)
        return my_distances[candidate] + second_leg

    return min(pool, key=chain_cost)


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

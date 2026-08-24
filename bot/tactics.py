"""High-level tactical strategy selection.

`StrategySelector` decides *which* strategy should control the current
turn -- escape a trap, press an advantage, go for food, play it safe, or
improve position -- from a pre-computed `GameAnalysis` (see
`game.analysis`). The chosen strategy then decides the actual move.

This is a separate layer from `bot.strategy`: those strategies each rank
every direction from one heuristic, without distinguishing what kind of
situation they're in. This module builds the decision as a two-step
"which tactic, then which move" pipeline instead, per an explicit
priority hierarchy (escape > attack > aggressive > food > survival >
territory), reusing the already-validated building blocks from
`bot.strategy` and `game.trap` rather than reinventing them.
`TacticalStrategy`, at the bottom of this file, adapts the pipeline to
`bot.strategy.Strategy` so it can be passed into `SnakeBot` -- see
`main.py`, which runs it live.
"""
from __future__ import annotations

import random
from abc import ABC, abstractmethod
from typing import Callable

from bot.strategy import Strategy as MoveStrategy
from bot.strategy import (
    _best_survival_moves,
    _food_seeking_move,
    _manhattan,
    _open_moves,
    _roomiest,
    _roomy_moves,
)
from game.analysis import GameAnalysis, analyze
from game.direction import Direction, step
from game.safety import SafetyContext
from game.snake import Snake
from game.state import TurnState

DEFAULT_ATTACK_THRESHOLD = 0.7
DEFAULT_AGGRESSIVE_THRESHOLD = 0.3
DEFAULT_FOOD_THRESHOLD = 0.6
DEFAULT_SURVIVAL_DEPTH = 5


class Strategy(ABC):
    @abstractmethod
    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        """Return the move for this turn, given a pre-computed analysis."""


class EscapeStrategy(Strategy):
    """Pure survival: ignores food and the opponent's position entirely:
    among whichever moves guarantee surviving longest (simulated up to
    `DEFAULT_SURVIVAL_DEPTH` turns ahead, both bodies frozen -- see
    `game.simulate`), picks the one leaving the most room to maneuver.
    If nothing survives even one step, every direction is equally
    hopeless (each one is out of bounds or already occupied, by
    definition of there being no safe move) -- picks arbitrarily rather
    than pretend one dead end is better than another.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        candidates, _ = _best_survival_moves(context, DEFAULT_SURVIVAL_DEPTH)
        return _roomiest(context, candidates)


def _opponent_space_after(context: SafetyContext, opponent: Snake, direction: Direction) -> int:
    """How much reachable space `opponent` would have left if we took
    `direction` -- the shared pressure metric behind `AttackStrategy` and
    `AggressiveStrategy`."""
    opponent_base_blocked = (opponent.occupied - {opponent.head}) | context.me.occupied
    my_next_head = step(context.me.head, direction)
    return context.board.reachable_area(opponent.head, opponent_base_blocked | {my_next_head})


def _non_trapping_candidates(context: SafetyContext) -> list[Direction]:
    """Safe moves that don't wall us into a cut-off pocket, falling back
    to every safe move if all of them do -- shared by
    Attack/Aggressive/SurvivalStrategy."""
    return _open_moves(context) or context.safe_moves


def _roomy_or_safe(context: SafetyContext) -> list[Direction]:
    """Safe moves that don't lead into a pocket smaller than our own
    body, falling back to every safe move if all of them do -- used by
    `FoodStrategy`."""
    return _roomy_moves(context, min_area=len(context.me.occupied)) or context.safe_moves


class AttackStrategy(Strategy):
    """Presses an advantage: among our safe moves that don't wall us into
    a cut-off pocket (see `game.trap.is_trap` -- pressing an attack is
    exactly when we can't afford our own escape route closing behind us),
    picks whichever leaves the opponent's reachable space smallest --
    cutting a corridor or occupying a bottleneck falls out of that same
    measure without needing separate cases for each.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        candidates = _non_trapping_candidates(context)
        opponent = context.opponent
        if opponent is None:
            return candidates[0]

        return min(candidates, key=lambda d: _opponent_space_after(context, opponent, d))


class AggressiveStrategy(Strategy):
    """More relentless than `AttackStrategy`: presses even a modest
    squeeze opportunity (see `StrategySelector`'s lower
    `aggressive_threshold`) instead of passing it up for food. Ranks
    safe, non-self-trapping moves the same way `AttackStrategy` does --
    by how much they shrink the opponent's reachable space -- but breaks
    ties by closing the distance to the opponent's head instead of
    picking arbitrarily, so it keeps hunting them toward a corner across
    several turns rather than only reacting once a trap has already
    fallen into our lap.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        candidates = _non_trapping_candidates(context)
        opponent = context.opponent
        if opponent is None:
            return candidates[0]

        return min(
            candidates,
            key=lambda d: (
                _opponent_space_after(context, opponent, d),
                _manhattan(step(context.me.head, d), opponent.head),
            ),
        )


class FoodStrategy(Strategy):
    """Races for food: reuses `bot.strategy._best_food_target`, the same
    race-aware, chain-aware target selection the live bot's
    `LookaheadStrategy` already uses, restricted to moves that don't lead
    into a pocket smaller than our own body (see `Board.reachable_area`).
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        return _food_seeking_move(context, _roomy_or_safe(context))


class SurvivalStrategy(Strategy):
    """No immediate danger, but nothing worth doing either: preserves
    options rather than pursuing anything. Filters out any move that cuts
    us off from the rest of the open board (`game.trap.is_trap` -- a
    snapshot check, cheaper than `EscapeStrategy`'s multi-turn simulation,
    which is the point: this tier isn't an emergency), then picks
    whichever remaining move leaves the most reachable space.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        return _roomiest(context, _non_trapping_candidates(context))


class TerritoryStrategy(Strategy):
    """Default, proactive tier: no filtering beyond immediate safety --
    just maximizes reachable space/mobility, since that's both a
    reasonable stand-in for "keep my options open" and what gives future
    turns the best shot at whichever food or tactical opportunity comes
    up next.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        return _roomiest(context, context.safe_moves)


def _should_escape(analysis: GameAnalysis) -> bool:
    return analysis.immediate_danger or analysis.i_am_trappable


def _is_board_crowded(analysis: GameAnalysis) -> bool:
    return analysis.board_crowded


class StrategySelector:
    """Picks which `Strategy` should control the current turn -- not the
    move itself, see the class docstrings above for that -- following a
    fixed priority order:

    1. `EscapeStrategy`, whenever `analysis.immediate_danger` or
       `analysis.i_am_trappable` -- this check runs first and returns
       immediately, so nothing below it can ever override escape,
       including a high `attack_opportunity_score`: a 0.95 attack score
       alongside `immediate_danger=True` still selects escape, and
       because `i_am_trappable` is part of the same check, an attack that
       would leave us trappable is never reached either.
    2. `AttackStrategy`, when `analysis.opponent_trappable` or
       `attack_opportunity_score` clears `attack_threshold`.
    3. `AggressiveStrategy`, when `attack_opportunity_score` clears the
       lower `aggressive_threshold` but not `attack_threshold` -- a
       squeeze opportunity too modest for full `AttackStrategy` still
       presses it (and closes in on the opponent while doing so) instead
       of passing it up for food.
    4. `FoodStrategy`, when the food is reachable *and* the race for it
       is winnable *and* `food_opportunity_score` clears `food_threshold`
       -- being reachable and nearby isn't enough on its own if the score
       (which already factors in race margin) doesn't clear the bar.
    5. `SurvivalStrategy`, when `analysis.board_crowded` -- no tactical
       opportunity right now, but space is getting tight enough to start
       favoring options over immediate plans.
    6. `TerritoryStrategy` otherwise -- the default.

    `attack_threshold`/`aggressive_threshold`/`food_threshold` are
    constructor arguments rather than module constants so callers can
    tune them (or expose them as CLI flags/config) without editing this
    file. Each `Strategy` is instantiated once, here, and the same
    instances are returned on every call -- `select()` never constructs a
    new one.
    """

    def __init__(
        self,
        attack_threshold: float = DEFAULT_ATTACK_THRESHOLD,
        aggressive_threshold: float = DEFAULT_AGGRESSIVE_THRESHOLD,
        food_threshold: float = DEFAULT_FOOD_THRESHOLD,
    ):
        self.attack_threshold = attack_threshold
        self.aggressive_threshold = aggressive_threshold
        self.food_threshold = food_threshold

        self.escape = EscapeStrategy()
        self.attack = AttackStrategy()
        self.aggressive = AggressiveStrategy()
        self.food = FoodStrategy()
        self.survival = SurvivalStrategy()
        self.territory = TerritoryStrategy()

        # Priority order, condition-then-strategy: `select()` just walks
        # this and returns the first match, so each numbered tier above
        # is exactly one entry here, in the same order.
        self._priority: list[tuple[Callable[[GameAnalysis], bool], Strategy]] = [
            (_should_escape, self.escape),
            (self._should_attack, self.attack),
            (self._is_aggressive_opportunity, self.aggressive),
            (self._should_seek_food, self.food),
            (_is_board_crowded, self.survival),
        ]

    def select(self, state: TurnState, analysis: GameAnalysis) -> Strategy:
        for should_select, strategy in self._priority:
            if should_select(analysis):
                return strategy
        return self.territory

    def _should_attack(self, analysis: GameAnalysis) -> bool:
        return analysis.opponent_trappable or analysis.attack_opportunity_score >= self.attack_threshold

    def _is_aggressive_opportunity(self, analysis: GameAnalysis) -> bool:
        return analysis.attack_opportunity_score >= self.aggressive_threshold

    def _should_seek_food(self, analysis: GameAnalysis) -> bool:
        return (
            analysis.can_reach_food
            and analysis.food_race_winnable
            and analysis.food_opportunity_score >= self.food_threshold
        )


class TacticalStrategy(MoveStrategy):
    """Adapts `StrategySelector` to the `bot.strategy.Strategy` interface
    `SnakeBot` expects, so this pipeline can be passed in like any other
    strategy (see `main.py`). Computes a `GameAnalysis` once per turn,
    asks `StrategySelector` which tactic applies, and returns that
    tactic's move.
    """

    def __init__(self, selector: StrategySelector | None = None):
        self._selector = selector or StrategySelector()

    def choose_direction(self, state: TurnState) -> Direction:
        analysis = analyze(state)
        strategy = self._selector.select(state, analysis)
        return strategy.choose_move(state, analysis)

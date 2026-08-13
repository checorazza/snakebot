"""High-level tactical strategy selection.

`StrategySelector` decides *which* strategy should control the current
turn -- escape a trap, press an advantage, go for food, play it safe, or
improve position -- from a pre-computed `GameAnalysis` (see
`game.analysis`). The chosen strategy then decides the actual move.

This is a separate layer from `bot.strategy`: those strategies each pick
a move directly from the board every turn (and are what the bot actually
runs today -- see `main.py`). This module builds the same decision as a
two-step "which tactic, then which move" pipeline instead, per an
explicit priority hierarchy (escape > attack > food > survival >
territory) rather than one heuristic ranking every direction at once.
It isn't wired into the live bot; see the `Strategy` classes here as a
starting point for each tactic's move-selection, reusing the
already-validated building blocks from `bot.strategy` and `game.trap`
rather than reinventing them.
"""
from __future__ import annotations

import random
from abc import ABC, abstractmethod

from bot.strategy import _best_food_target, _manhattan
from game.analysis import GameAnalysis
from game.board import Board
from game.direction import Direction, step
from game.simulate import deepest_survivable
from game.snake import opponent_snake, own_snake
from game.state import TurnState
from game.trap import is_trap

DEFAULT_ATTACK_THRESHOLD = 0.7
DEFAULT_FOOD_THRESHOLD = 0.6
DEFAULT_SURVIVAL_DEPTH = 5


class Strategy(ABC):
    @abstractmethod
    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        """Return the move for this turn, given a pre-computed analysis."""

    @staticmethod
    def _safe_directions(board: Board, head: tuple[int, int], blocked: frozenset) -> list[Direction]:
        return [
            d for d in Direction if board.in_bounds(*step(head, d)) and step(head, d) not in blocked
        ]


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
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        safe = self._safe_directions(board, me.head, blocked)
        if not safe:
            return random.choice(list(Direction))

        survival = {
            d: 1 + deepest_survivable(board, step(me.head, d), blocked, DEFAULT_SURVIVAL_DEPTH - 1)
            for d in safe
        }
        best = max(survival.values())
        candidates = [d for d in safe if survival[d] == best]
        return max(candidates, key=lambda d: board.reachable_area(step(me.head, d), blocked))


class AttackStrategy(Strategy):
    """Presses an advantage: among our safe moves that don't wall us into
    a cut-off pocket (see `game.trap.is_trap` -- pressing an attack is
    exactly when we can't afford our own escape route closing behind us),
    picks whichever leaves the opponent's reachable space smallest --
    cutting a corridor or occupying a bottleneck falls out of that same
    measure without needing separate cases for each.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        safe = self._safe_directions(board, me.head, blocked)
        if not safe:
            return random.choice(list(Direction))

        roomy = [d for d in safe if not is_trap(board, step(me.head, d), blocked)]
        candidates = roomy or safe

        if opponent is None:
            return candidates[0]

        opponent_base_blocked = (opponent.occupied - {opponent.head}) | me.occupied

        def opponent_space_after(d: Direction) -> int:
            return board.reachable_area(opponent.head, opponent_base_blocked | {step(me.head, d)})

        return min(candidates, key=opponent_space_after)


class FoodStrategy(Strategy):
    """Races for food: reuses `bot.strategy._best_food_target`, the same
    race-aware, chain-aware target selection the live bot's
    `LookaheadStrategy` already uses, restricted to moves that don't lead
    into a pocket smaller than our own body (see `Board.reachable_area`).
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        safe = self._safe_directions(board, me.head, blocked)
        if not safe:
            return random.choice(list(Direction))

        own_length = len(me.occupied)
        roomy = [d for d in safe if board.reachable_area(step(me.head, d), blocked) >= own_length]
        candidates = roomy or safe

        target = _best_food_target(board, me.head, opponent.head if opponent else None, blocked)
        if target is None:
            return max(candidates, key=lambda d: board.reachable_area(step(me.head, d), blocked))

        return min(candidates, key=lambda d: _manhattan(step(me.head, d), target))


class SurvivalStrategy(Strategy):
    """No immediate danger, but nothing worth doing either: preserves
    options rather than pursuing anything. Filters out any move that cuts
    us off from the rest of the open board (`game.trap.is_trap` -- a
    snapshot check, cheaper than `EscapeStrategy`'s multi-turn simulation,
    which is the point: this tier isn't an emergency), then picks
    whichever remaining move leaves the most reachable space.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        safe = self._safe_directions(board, me.head, blocked)
        if not safe:
            return random.choice(list(Direction))

        open_directions = [d for d in safe if not is_trap(board, step(me.head, d), blocked)]
        candidates = open_directions or safe
        return max(candidates, key=lambda d: board.reachable_area(step(me.head, d), blocked))


class TerritoryStrategy(Strategy):
    """Default, proactive tier: no filtering beyond immediate safety --
    just maximizes reachable space/mobility, since that's both a
    reasonable stand-in for "keep my options open" and what gives future
    turns the best shot at whichever food or tactical opportunity comes
    up next.
    """

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        board = state.board
        me = own_snake(board, state.side)
        if me is None:
            return random.choice(list(Direction))

        opponent = opponent_snake(board, state.side)
        blocked = me.occupied | (opponent.occupied if opponent else frozenset())
        safe = self._safe_directions(board, me.head, blocked)
        if not safe:
            return random.choice(list(Direction))

        return max(safe, key=lambda d: board.reachable_area(step(me.head, d), blocked))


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
    3. `FoodStrategy`, when the food is reachable *and* the race for it
       is winnable *and* `food_opportunity_score` clears `food_threshold`
       -- being reachable and nearby isn't enough on its own if the score
       (which already factors in race margin) doesn't clear the bar.
    4. `SurvivalStrategy`, when `analysis.board_crowded` -- no tactical
       opportunity right now, but space is getting tight enough to start
       favoring options over immediate plans.
    5. `TerritoryStrategy` otherwise -- the default.

    `attack_threshold`/`food_threshold` are constructor arguments rather
    than module constants so callers can tune them (or expose them as CLI
    flags/config) without editing this file. Each `Strategy` is
    instantiated once, here, and the same instances are returned on every
    call -- `select()` never constructs a new one.
    """

    def __init__(
        self,
        attack_threshold: float = DEFAULT_ATTACK_THRESHOLD,
        food_threshold: float = DEFAULT_FOOD_THRESHOLD,
    ):
        self.attack_threshold = attack_threshold
        self.food_threshold = food_threshold

        self.escape = EscapeStrategy()
        self.attack = AttackStrategy()
        self.food = FoodStrategy()
        self.survival = SurvivalStrategy()
        self.territory = TerritoryStrategy()

    def select(self, state: TurnState, analysis: GameAnalysis) -> Strategy:
        if analysis.immediate_danger or analysis.i_am_trappable:
            return self.escape

        if analysis.opponent_trappable or analysis.attack_opportunity_score >= self.attack_threshold:
            return self.attack

        if (
            analysis.can_reach_food
            and analysis.food_race_winnable
            and analysis.food_opportunity_score >= self.food_threshold
        ):
            return self.food

        if analysis.board_crowded:
            return self.survival

        return self.territory

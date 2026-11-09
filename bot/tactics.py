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

from bot.cube_strategy import CubeStrategy
from bot.strategy import Play
from bot.strategy import Strategy as MoveStrategy
from bot.strategy import (
    _best_survival_moves,
    _manhattan,
    _open_moves,
    _roomiest,
)
from game.analysis import GameAnalysis, analyze
from game.bodies import order_body
from game.crash import CrashLedger
from game.shooting import (
    SHOT_MARGIN,
    can_shoot,
    cuts,
    hit_cell,
    severed,
    shot_payoff,
)
from game.star import is_invincible
from game.direction import Direction, step
from game.hesitation import OpponentWatch
from game.safety import SafetyContext
from game.search import Search
from game.snake import Snake
from game.state import TurnState

# Both attack tiers are gated on how much of the opponent's space our best
# move would cut off, as a 0-1 fraction (`GameAnalysis.attack_opportunity_score`).
# 1.0 means "only when the squeeze is total" -- the opponent has nowhere left
# to go -- which in the default configuration leaves `analysis.opponent_trappable`
# as the trigger that actually fires: a real, closable trap.
#
# They used to be 0.7 and 0.3, and hunting on a merely-promising score turned
# out to be the most expensive habit this bot had. Across 250 offline matches
# per setting, widening the gate from "already trapped" to any of {score >= 0.3,
# opponent's space < half of ours, < 3/4 of ours, < 30 cells, < 60 cells} cost
# food every time and roughly doubled our *own* deaths (10 -> 21 per 250),
# because chasing walks us into the same corridors we're trying to close.
# Finishing a trap is worth 1500 points; opening one from a standing start
# isn't, at least not against opponents who keep moving.
DEFAULT_ATTACK_THRESHOLD = 1.0
DEFAULT_AGGRESSIVE_THRESHOLD = 1.0

# Food is now the default plan rather than a tier that has to earn its turn:
# any reachable food clears this. See `StrategySelector`'s docstring for what
# the old 0.6 bar cost.
DEFAULT_FOOD_THRESHOLD = 0.0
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
    """Safe moves that don't wall us into a cut-off pocket *and* still
    leave room for our body once the opponent has had their move, falling
    back through the looser filters as each one empties -- shared by
    Attack/Aggressive/SurvivalStrategy."""
    uncontested = context.uncontested_moves
    return _narrow(_open_moves(context), uncontested) or uncontested or context.safe_moves


def _narrow(preferred: list[Direction], within: list[Direction]) -> list[Direction]:
    """`preferred` restricted to `within`, keeping `preferred`'s order."""
    return [d for d in preferred if d in within]


class AttackStrategy(Strategy):
    """Presses an advantage: among our safe moves that don't wall us into
    a cut-off pocket (see `game.trap.is_trap` -- pressing an attack is
    exactly when we can't afford our own escape route closing behind us),
    picks whichever leaves the opponent's reachable space smallest --
    cutting a corridor or occupying a bottleneck falls out of that same
    measure without needing separate cases for each. Ties go to the move
    that leaves *us* the most room: closing someone else's escape from
    inside a corridor of our own is how an attack turns into a trade.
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
            key=lambda d: (_opponent_space_after(context, opponent, d), -context.space_after(d)),
        )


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
    """Races for food, two moves deeper than the rest of this file: it
    plays each safe move, lets the opponent answer, plays our own best
    follow-up, and scores the board that results (see `game.search`). Closing on the best food target is
    the largest term in that score, so this is still the food tier -- it
    just stops taking food that hands the opponent the better half of the
    board, or that walks into a corridor which is only fatal after their
    reply.

    It used to rank the current board in one step: pick the best food
    target, then whichever safe move got closest to it by real path
    distance, restricted to moves that still fit our body once the
    opponent had taken their best cell (`SafetyContext.uncontested_moves`).
    That is still what `bot.strategy._food_seeking_move` does for
    `GreedyStrategy` and friends. Searching instead is worth about 57%
    of the head-to-head over 500 games, and turns a 48% record against
    `GreedyStrategy` into 55%.
    """

    def __init__(self, search: Search | None = None):
        self._search = search or Search()

    def choose_move(self, state: TurnState, analysis: GameAnalysis) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))

        return self._search.best_move(context, state.wanted)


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


def _should_escape(state: TurnState, analysis: GameAnalysis) -> bool:
    return analysis.immediate_danger or analysis.i_am_trappable


def _is_board_crowded(state: TurnState, analysis: GameAnalysis) -> bool:
    return analysis.board_crowded


class StrategySelector:
    """Picks which `Strategy` should control the current turn -- not the
    move itself, see the class docstrings above for that -- following a
    fixed priority order:

    There used to be a tier above this one, `CloseOutStrategy`, which
    ended a won match by crashing on purpose: a death stopped the game
    and moved the margin 1500, so a lead past that was already a win and
    the cheapest thing to do with it was collect it. v7 removed every
    part of that -- a crash ends nothing, pays the opponent nothing, and
    wipes our own score the first time (`game.crash`) -- so the tier is
    gone rather than switched off. The priority entries still take the
    `TurnState` as well as the analysis, because that is the shape a
    scoreboard-reading tier needs and the next one will want it.
    1. `EscapeStrategy`, whenever `analysis.immediate_danger` or
       `analysis.i_am_trappable` -- this check runs first and returns
       immediately, so nothing below it can ever override escape,
       including a high `attack_opportunity_score`: a 0.95 attack score
       alongside `immediate_danger=True` still selects escape, and
       because `i_am_trappable` is part of the same check, an attack that
       would leave us trappable is never reached either.
    2. `AttackStrategy`, when `analysis.opponent_trappable` (the
       opponent is down to fewer than `CRITICAL_SPACE_CELLS` cells and
       the trap only needs closing) or `attack_opportunity_score` clears
       `attack_threshold` -- which at its default of 1.0 means a total
       squeeze, so in practice this tier is the finisher and not the
       hunter. See the constants at the top of this file for the matches
       behind that number.
    3. `AggressiveStrategy`, when `attack_opportunity_score` clears the
       lower `aggressive_threshold` but not `attack_threshold` -- a
       squeeze opportunity too modest for full `AttackStrategy` still
       presses it (and closes in on the opponent while doing so) instead
       of passing it up for food. Both thresholds default to 1.0, which
       leaves this tier unreachable unless a caller raises
       `attack_threshold` above it; it's kept as the more relentless of
       the two rather than deleted, since it's the right behaviour once
       hunting *is* worth it -- it just isn't, by default.
    4. `FoodStrategy`, when food is reachable and `food_opportunity_score`
       clears `food_threshold` (the score already folds in the race
       margin, so a winnable race clears the bar from much further away
       than a lost one). This tier used to *also* require
       `analysis.food_race_winnable` outright, which turned out to be the
       single biggest points leak in the logged losses: it asked whether
       we'd win the race to the **nearest** food and, if not, dropped to
       `TerritoryStrategy` and stopped chasing food at all -- 34% of every
       turn played across the 21 full-length losses, roughly 51 turns a
       game spent circling while the opponent ate. `food_race_winnable`
       now reports whether *any* reachable food is winnable, and
       `bot.strategy._best_food_target` was already picking the best
       winnable one, so the nearest food being contested now just means
       heading for a different piece rather than for none.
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
        search: Search | None = None,
    ):
        self.attack_threshold = attack_threshold
        self.aggressive_threshold = aggressive_threshold
        self.food_threshold = food_threshold

        self.escape = EscapeStrategy()
        self.attack = AttackStrategy()
        self.aggressive = AggressiveStrategy()
        self.food = FoodStrategy(search)
        self.survival = SurvivalStrategy()
        self.territory = TerritoryStrategy()

        # Priority order, condition-then-strategy: `select()` just walks
        # this and returns the first match, so each numbered tier above
        # is exactly one entry here, in the same order.
        self._priority: list[tuple[Callable[[TurnState, GameAnalysis], bool], Strategy]] = [
            (_should_escape, self.escape),
            (self._should_attack, self.attack),
            (self._is_aggressive_opportunity, self.aggressive),
            (self._should_seek_food, self.food),
            (_is_board_crowded, self.survival),
        ]

    def select(self, state: TurnState, analysis: GameAnalysis) -> Strategy:
        for should_select, strategy in self._priority:
            if should_select(state, analysis):
                return strategy
        return self.territory

    def _should_attack(self, state: TurnState, analysis: GameAnalysis) -> bool:
        return analysis.opponent_trappable or analysis.attack_opportunity_score >= self.attack_threshold

    def _is_aggressive_opportunity(self, state: TurnState, analysis: GameAnalysis) -> bool:
        return analysis.attack_opportunity_score >= self.aggressive_threshold

    def _should_seek_food(self, state: TurnState, analysis: GameAnalysis) -> bool:
        return analysis.can_reach_food and analysis.food_opportunity_score >= self.food_threshold


def _best_shot(context: SafetyContext, multiplier: int, margin: int) -> Direction | None:
    """The best shot on offer, if any of them clears `margin`.

    Each direction is flown out to whatever stops it; one that hits
    nothing is worth the 5000 and no more.
    """
    best, best_payoff = None, margin
    for direction in Direction:
        payoff = _shot_payoff_along(context, direction, multiplier)
        if payoff is not None and payoff > best_payoff:
            best, best_payoff = direction, payoff
    return best


def _shot_payoff_along(
    context: SafetyContext, direction: Direction, multiplier: int
) -> int | None:
    """What shooting this way is worth, or None if it hits nothing.

    The distances have to be measured on the board the shot *leaves*,
    not the one it is fired from: the cells it cuts are their body now
    and `*` a moment later, so walling them off -- which is what
    `SafetyContext.blocked` does -- hides the whole prize and makes
    every shot look like a flat -5000. Cut cells inside a blast zone
    never become food at all and are dropped first (`game.bombs`).
    """
    theirs = context.opponent.occupied
    hit = hit_cell(context.board, context.me.head, direction, context.walls, theirs)
    if hit is None:
        return None
    body = order_body(context.opponent.head, theirs)
    cut = tuple(c for c in severed(body.cells, hit) if c not in context.blast)
    if not cut:
        return None
    freed = (context.blocked | context.blast) - set(cut)
    reach = context.board.distances_from(context.me.head, freed)
    their_reach = context.board.distances_from(context.opponent.head, freed)
    return shot_payoff(cut, reach, their_reach, multiplier)


def _behind(state: TurnState) -> bool:
    """Whether we trail on points -- see `game.hesitation` for why a
    standoff is only worth breaking then."""
    return state.lead < 0


class TacticalStrategy(MoveStrategy):
    """Adapts `StrategySelector` to the `bot.strategy.Strategy` interface
    `SnakeBot` expects, so this pipeline can be passed in like any other
    strategy (see `main.py`). Computes a `GameAnalysis` once per turn,
    asks `StrategySelector` which tactic applies, and returns that
    tactic's move.

    It is also where the facts carried between turns live, and there are
    two. How long the opponent has been stalling over the edible digit
    (`game.hesitation`), and how many times each side has crashed
    (`game.crash`) -- which the payload never says and which decides
    whether the next crash costs a whole score or 500. Both are written
    onto the state before anything reads it, so the search prices the
    race and the risk with them.
    """

    def __init__(
        self,
        selector: StrategySelector | None = None,
        watch: OpponentWatch | None = None,
        crashes: CrashLedger | None = None,
        shot_margin: int = SHOT_MARGIN,
        cube: CubeStrategy | None = None,
    ):
        self._selector = selector or StrategySelector()
        self._watch = watch or OpponentWatch()
        self._crashes = crashes or CrashLedger()
        self._shot_margin = shot_margin
        self._cube = cube or CubeStrategy()

    def choose_direction(self, state: TurnState) -> Direction:
        return self.choose_play(state).direction

    def choose_play(self, state: TurnState) -> Play:
        """The whole turn: a move, or a shot along the same direction.

        The shot is asked about second and only wins on a clear margin,
        because it is the one action here that spends points to make
        points -- 5000 of them, hit or miss, for food the snake we cut is
        standing next to (`game.shooting`).

        A v11 cube is another game to look at, and `bot.cube_strategy`
        plays it from start to finish.
        """
        if state.cube is not None:
            return self._cube.choose_play(state)
        direction = self._move_for(state)
        shot = self._worth_shooting(state)
        return Play(shot, shoot=True) if shot is not None else Play(direction)

    def _worth_shooting(self, state: TurnState) -> Direction | None:
        """The direction worth shooting along, or None -- which is nearly
        always, and at a low multiplier always."""
        if not can_shoot(state.my_score):
            return None
        if not cuts(is_invincible(state.their_invincible)):
            return None  # a shot at a star cuts nothing and still costs 5000
        context = SafetyContext.for_turn(state)
        if context is None or context.opponent is None:
            return None
        return _best_shot(context, state.multiplier, self._shot_margin)

    def _move_for(self, state: TurnState) -> Direction:
        watched = self._watch.observe(state.game_id, state.board, state.side, behind=_behind(state))
        state.their_delay = watched.their_delay
        counted = self._crashes.observe(state.game_id, state.board, state.side)
        state.crashed, state.their_crashed = counted.mine, counted.theirs
        analysis = analyze(state)
        strategy = self._selector.select(state, analysis)
        return strategy.choose_move(state, analysis)

    def forget(self, game_id: str) -> None:
        self._watch.forget(game_id)
        self._crashes.forget(game_id)
        self._cube.forget(game_id)

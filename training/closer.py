"""Arena opponents that cash a winning lead in, and the control that
cannot.

`rivaluno` beats this bot with one habit and, as far as the logs
show, no other: the moment their lead passes what dying costs they walk
into a body and end the match (see `game.closeout` for the twenty games
and the evidence that every one of those deaths was a choice). None of
the other arena strategies has ever done it, so measuring the rule
against them measures only half of it -- our own close-outs, never the
ones played against us. `closing` wraps any strategy in the habit;
`blind_to_close_outs` is the reverse, the same tactical bot with the
rule switched off, which is the control every A/B here wants.
"""
from __future__ import annotations

from typing import Callable

from bot.strategy import Strategy
from bot.tactics import StrategySelector, TacticalStrategy
from game.closeout import fatal_move, wins_by_ending_now
from game.direction import Direction
from game.safety import SafetyContext
from game.search import Search
from game.state import TurnState


class ClosingStrategy(Strategy):
    """`inner`, plus the one habit: end the match as soon as the lead is
    past saving."""

    def __init__(self, inner: Strategy):
        self._inner = inner

    def choose_direction(self, state: TurnState) -> Direction:
        if wins_by_ending_now(state.lead):
            context = SafetyContext.for_turn(state)
            move = fatal_move(context) if context else None
            if move is not None:
                return move
        return self._inner.choose_direction(state)

    def forget(self, game_id: str) -> None:
        self._inner.forget(game_id)


def closing(make_inner: Callable[[], Strategy]) -> Callable[[], ClosingStrategy]:
    """A factory for `inner` wrapped in the close-out habit."""
    return lambda: ClosingStrategy(make_inner())


def blind_to_close_outs() -> TacticalStrategy:
    """The live bot with the close-out switched off -- identical code,
    identical depth, blind to this one rule and nothing else.

    The same switch the home screen's checkbox throws, so this control is
    literally one of the two ways the bot ships rather than a rig built for
    measuring. It used to be an unreachable `close_out_cushion`, which
    behaved the same and said less.
    """
    return TacticalStrategy(StrategySelector(close_out=False))


def unbounded_horizon() -> TacticalStrategy:
    """The live bot pricing the multiplier against the whole move budget.

    The control for the horizon change: identical code, same close-out,
    blind only to the fact that the match ends at a 1500-point margin and
    so has far fewer bites left than `moves_left` suggests. See
    `game.search._food_still_to_multiply`.
    """
    return TacticalStrategy(StrategySelector(search=Search(bounded_horizon=False)))


def weighing_pickups(weight: float) -> Callable[[], TacticalStrategy]:
    """The live bot with `game.search`'s pickup term at `weight`.

    The question the logs raise: against a rival who ends the match early
    we took 61 pickups to their 38 and 19 bites to their 33, and lost all
    ten. A multiplier is paid back over the bites that come after it, and
    a match that ends at a 1500-point margin has far fewer of those left
    than `moves_left` suggests."""
    return lambda: TacticalStrategy(StrategySelector(search=Search(pickup_weight=weight)))

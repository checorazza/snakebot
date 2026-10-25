"""Arena opponents that are the live bot with one number changed.

The only honest control for a parameter is the same code with only that
parameter different -- same depth, same tactics, same everything else --
so each of these builds a `TacticalStrategy` and swaps exactly one thing.
"""
from __future__ import annotations

from typing import Callable

from bot.tactics import StrategySelector, TacticalStrategy
from game.search import Search


def with_budget(seconds: float) -> Callable[[], TacticalStrategy]:
    """The live bot with `game.search`'s time budget set to `seconds`.

    The budget decides how far past the base three plies the search gets
    to look, and v8 made it bind for the first time. It was set to 0.12
    when a turn cost about 12 ms, explicitly as an order of magnitude
    more than the bot had ever needed. On a 20-30 board a turn costs
    about 31 ms, and the projection that guards the next round
    (`ROUND_COST`) therefore refuses it: across 174 real v8 turns the
    search stayed at the base depth on 150 of them.
    """
    return lambda: TacticalStrategy(StrategySelector(search=Search(time_budget=seconds)))


def with_pickup_weight(weight: float) -> Callable[[], TacticalStrategy]:
    """The live bot with the multiplier term at `weight`."""
    return lambda: TacticalStrategy(
        StrategySelector(search=Search(pickup_weight=weight))
    )


def with_softness(softness: float) -> Callable[[], TacticalStrategy]:
    """The live bot reading the first digit's race at `softness`.

    0.7 is what shipped through v7, fitted on 12-20 boards. On a v8 board
    most races start four or more turns apart, where 0.7 has saturated
    and the odds stop responding to a step nearer -- see the note on
    `game.chain.RACE_SOFTNESS` for the calibration table.
    """
    return lambda: TacticalStrategy(
        StrategySelector(search=Search(race_softness=softness))
    )


def with_early_credit(credit: float) -> Callable[[], TacticalStrategy]:
    """The live bot handing back `credit` of the wait beside a digit that
    is not yet edible -- the only thing that makes being nearer to the
    *next* digit worth anything (`game.chain.EARLY_ARRIVAL_CREDIT`).

    Ships at 0. Crediting half of it was measured under v5 and was a
    disaster; the v8 logs say the other side of that trade costs us three
    steps of the next race every time we win one. Both facts are in the
    note on the constant.
    """
    return lambda: TacticalStrategy(
        StrategySelector(search=Search(early_credit=credit))
    )


def with_shot_margin(margin: int) -> Callable[[], TacticalStrategy]:
    """The live bot requiring `margin` points of expected gain before it
    fires (`game.shooting.SHOT_MARGIN`). A margin no shot can reach is
    the control: a bot that never shoots."""
    return lambda: TacticalStrategy(shot_margin=margin)


def with_decay(decay: float) -> Callable[[], TacticalStrategy]:
    """The live bot discounting the digit run at `decay` a step."""
    return lambda: TacticalStrategy(StrategySelector(search=Search(food_decay=decay)))

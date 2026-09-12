"""An arena opponent that camps beside the edible digit without taking it.

Read off ten logged matches against one real opponent: it closed to two
or three cells of the edible digit and circled there, biting -- if at
all -- in the last moves of the game. Against a bot that races properly
that is a stalemate, and two of the ten ended 150-150 with no bite by
either side. `game.hesitation` is the answer; this is the opponent to
measure it against, since none of the other arena strategies stall.
"""
from __future__ import annotations

import random

from bot.strategy import Strategy, _roomiest
from game.direction import Direction, step
from game.safety import SafetyContext
from game.sequence import edible
from game.state import TurnState

DEFAULT_DISTANCE = 2


class CamperStrategy(Strategy):
    """Heads for the edible digit, then holds `distance` steps from it and
    never steps onto it. Avoids immediate death and wrong digits like
    every other strategy; otherwise ranks moves by how close they leave
    it to its chosen distance."""

    def __init__(self, distance: int = DEFAULT_DISTANCE):
        self._distance = distance

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))
        prizes = set(edible(context.board, state.wanted))
        candidates = _declining(context, prizes)
        if not prizes:
            return _roomiest(context, candidates)
        return min(candidates, key=lambda d: self._off_station(context, d, prizes))

    def _off_station(self, context: SafetyContext, direction: Direction, prizes: set) -> tuple:
        head = step(context.me.head, direction)
        distances = context.board.distances_from(head, context.blocked)
        nearest = min((distances.get(cell, float("inf")) for cell in prizes), default=float("inf"))
        return abs(nearest - self._distance), -context.space_after(direction)


def _declining(context: SafetyContext, prizes: set) -> list[Direction]:
    """Safe moves that don't bite the digit, roomiest pool first."""
    for pool in (context.uncontested_moves, context.safe_moves):
        declining = [d for d in pool if step(context.me.head, d) not in prizes]
        if declining:
            return declining
    return context.safe_moves

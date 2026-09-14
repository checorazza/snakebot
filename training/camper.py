"""Arena opponents that don't take the edible digit when they could.

Read off the logged matches against one real opponent, which stalled in
three different ways across three runs:

* the `camper` closed to two or three cells of the edible digit and
  circled there, biting -- if at all -- in the last moves of the game;
* the `dawdler` did go for digits, but sat a step from one for eight
  turns working round its own coil before taking it;
* the `hoverer` kept its distance entirely, circling eight or ten cells
  off and never closing, which against a bot waiting for it to open the
  window is a 150-150 draw.

Against a bot that races properly these are traps of three kinds -- a
stalemate, a race that isn't there, and a mirror -- and none of the other
arena strategies stalls at all. `game.hesitation` is the answer to all
three; these are the opponents to measure it against.
"""
from __future__ import annotations

import random

from bot.strategy import Strategy, _roomiest
from game.direction import Direction, step
from game.safety import SafetyContext
from game.sequence import edible
from game.state import TurnState

DEFAULT_DISTANCE = 2
DAWDLER_PATIENCE = 8
HOVERER_DISTANCE = 8


class CamperStrategy(Strategy):
    """Heads for the edible digit, then holds `distance` steps from it.
    With `patience` None it never steps onto the digit; with a number, it
    takes the digit once it has spent that many turns beside it. Avoids
    immediate death and wrong digits like every other strategy; otherwise
    ranks moves by how close they leave it to its chosen distance."""

    def __init__(self, distance: int = DEFAULT_DISTANCE, patience: int | None = None):
        self._distance = distance
        self._patience = patience
        self._beside = 0

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))
        prizes = set(edible(context.board, state.wanted))
        if not prizes:
            return _roomiest(context, _declining(context, prizes))
        if self._out_of_patience(context, prizes):
            return min(context.safe_moves, key=lambda d: self._off_station(context, d, prizes, 0))
        candidates = _declining(context, prizes)
        return min(candidates, key=lambda d: self._off_station(context, d, prizes, self._distance))

    def _out_of_patience(self, context: SafetyContext, prizes: set) -> bool:
        """Whether it has waited beside the digit as long as it means to.
        Counts the turns spent within two steps of it -- circling it, a
        snake alternates between one step off and two."""
        if self._patience is None:
            return False
        distances = context.board.distances_from(context.me.head, context.blocked)
        beside = any(distances.get(cell, float("inf")) <= 2 for cell in prizes)
        self._beside = self._beside + 1 if beside else 0
        return self._beside > self._patience

    def _off_station(self, context: SafetyContext, direction: Direction, prizes: set, distance: int) -> tuple:
        head = step(context.me.head, direction)
        distances = context.board.distances_from(head, context.blocked)
        nearest = min((distances.get(cell, float("inf")) for cell in prizes), default=float("inf"))
        return abs(nearest - distance), -context.space_after(direction)


def make_dawdler() -> CamperStrategy:
    """The opponent that takes the digit, eventually."""
    return CamperStrategy(distance=1, patience=DAWDLER_PATIENCE)


def make_hoverer() -> CamperStrategy:
    """The opponent that never comes near the digit at all."""
    return CamperStrategy(distance=HOVERER_DISTANCE)


def _declining(context: SafetyContext, prizes: set) -> list[Direction]:
    """Safe moves that don't bite the digit, roomiest pool first."""
    for pool in (context.uncontested_moves, context.safe_moves):
        declining = [d for d in pool if step(context.me.head, d) not in prizes]
        if declining:
            return declining
    return context.safe_moves

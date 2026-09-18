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

# How much heavier a step toward a pickup counts than a step toward the
# edible digit, for `FarmerStrategy`. Fitted to the logged opponent's
# pickup and bite rates, not chosen.
FARMER_BIAS = 2.0
FAR = 999.0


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


class FarmerStrategy(Strategy):
    """Chases the `X` pickups, and eats digits on the way.

    Modelled on the one logged opponent the bot could not beat under the
    v4 rules: across three matches it took 13, 13 and 7 pickups to our 8,
    8 and 3 while biting no more digits than we did, and won all three on
    the multiplier alone. Its moves closed on a pickup or a digit 87% of
    the time, against 80% for us.

    The policy is the simplest thing with that profile: walk down the sum
    of the distance to the nearest pickup and the distance to the edible
    digit, with the pickup weighted `bias` times heavier, and swallow
    whichever of the two the step happens to land on. It is not a clever
    bot -- it has no search and no idea the opponent exists -- which is
    the point: if it out-multiplies us, that is our bug and not its
    brilliance.
    """

    def __init__(self, bias: float = FARMER_BIAS):
        self._bias = bias

    def choose_direction(self, state: TurnState) -> Direction:
        context = SafetyContext.for_turn(state)
        if context is None or not context.safe_moves:
            return random.choice(list(Direction))
        pickups = set(context.board.multiplier_positions())
        digits = set(edible(context.board, state.wanted))
        taking = _taking(context, pickups, digits)
        if taking:
            return taking
        pool = context.uncontested_moves or context.safe_moves
        return min(pool, key=lambda d: self._cost(context, d, pickups, digits))

    def _cost(self, context: SafetyContext, direction: Direction, pickups: set, digits: set) -> tuple:
        head = step(context.me.head, direction)
        distances = context.board.distances_from(head, context.blocked)
        return (
            self._bias * _nearest(distances, pickups) + _nearest(distances, digits),
            -context.space_after(direction),
        )


def _taking(context: SafetyContext, pickups: set, digits: set) -> Direction | None:
    """A safe step that lands on a prize, pickups first, or None."""
    for prizes in (pickups, digits):
        for direction in context.safe_moves:
            if step(context.me.head, direction) in prizes:
                return direction
    return None


def _nearest(distances: dict, cells: set) -> float:
    """Steps to the closest of `cells`, or a big number if none is
    reachable -- big rather than infinite so the two terms still add."""
    return min((distances.get(cell, FAR) for cell in cells), default=FAR)


def make_farmer() -> FarmerStrategy:
    """The opponent that wins on multiplier."""
    return FarmerStrategy()

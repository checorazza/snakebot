"""Opponents for the cube arena that want something else.

Measuring the bot against itself with one number changed says whether
the number matters, and nothing about how the bot holds up against a
player with other ideas. These three have them:

* `Hunter` goes after the other snake and stays on top of it.
* `Gunner` lines up shots and takes them well before they pay.
* `Stargazer` drops what it is doing for a star, and spends the fifty
  turns it buys ramming.

They share the bot's memory, paths and fear of dying, so what a match
against one measures is the style and not a weaker player.
"""
from __future__ import annotations

from bot.cube_strategy import AVERAGE_BITE, CubeStrategy, CubeTurn, CubeWeights
from game.cube import Cell, CubeDirection, in_bounds, manhattan, step
from game.shooting import SHOT_COST

# How strongly each one is drawn to what it wants, in average bites. Kept
# low on purpose: with ten times this they starve chasing it, and a rival
# that always loses measures nothing.
CHASE_PULL = 0.1
AIM_PULL = 0.6
RAM_PULL = 0.3
# Turns a sighting of the other head is worth following.
SCENT = 25
# What fifty free turns are worth to the stargazer, per multiplier step.
# The bot says 150.
STAR_FEVER = 600.0


class HunterTurn(CubeTurn):
    pull = CHASE_PULL

    def _lure(self, direction: CubeDirection) -> float:
        return super()._lure(direction) + self._chase(direction)

    def _chase(self, direction: CubeDirection) -> float:
        """Worth something when it brings us closer to their head."""
        prey = self._prey()
        here = self._memory.head
        cell = step(here, direction)
        if prey is None or not self._can_enter(cell):
            return 0.0
        closer = manhattan(here, prey) - manhattan(cell, prey)
        return closer * self.pull * AVERAGE_BITE * self._state.multiplier

    def _can_enter(self, cell: Cell) -> bool:
        """Free ground -- or, with a star in us, the rival themselves."""
        return cell not in self._solid or (self._free and cell in self._memory.rival)

    def _prey(self) -> Cell | None:
        age = self._memory.turn - self._memory.rival_head_turn
        return self._memory.rival_head if age < SCENT else None


class GunnerTurn(CubeTurn):
    # Willing to lose most of what the shot costs just to cut the rival.
    shot_margin = -0.7 * SHOT_COST

    def _lure(self, direction: CubeDirection) -> float:
        return super()._lure(direction) + self._aim(direction)

    def _aim(self, direction: CubeDirection) -> float:
        """Worth something when it leaves their body in a line of fire."""
        cell = step(self._memory.head, direction)
        if cell in self._solid or not in_bounds(cell, self._memory.size):
            return 0.0
        in_line = any(_lined_up(cell, target) for target in self._memory.rival)
        return in_line * AIM_PULL * AVERAGE_BITE * self._state.multiplier


class StargazerTurn(HunterTurn):
    pull = RAM_PULL

    def _prey(self) -> Cell | None:
        return super()._prey() if self._free else None


def _lined_up(cell: Cell, target: Cell) -> bool:
    """Whether one straight line joins the two."""
    return sum(1 for a, b in zip(cell, target) if a != b) == 1


class Hunter(CubeStrategy):
    def __init__(self) -> None:
        super().__init__(CubeWeights(contested=1.0))  # never gives up a prize

    def _look_at(self, state, memory) -> CubeTurn:
        return HunterTurn(state, memory, self._weights)


class Gunner(CubeStrategy):
    def _look_at(self, state, memory) -> CubeTurn:
        return GunnerTurn(state, memory, self._weights)


class Stargazer(CubeStrategy):
    def __init__(self) -> None:
        super().__init__(CubeWeights(star=STAR_FEVER))

    def _look_at(self, state, memory) -> CubeTurn:
        return StargazerTurn(state, memory, self._weights)

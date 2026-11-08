"""Shortest paths through the cube, from the head outwards.

One flood fill answers two questions at once for every cell: how far it
is, and which first moves start a shortest path to it. In three
dimensions most cells have several, and that freedom is what lets the
strategy dodge a risk without giving up the distance.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from game.cube import Cell, CubeDirection, in_bounds, step

DIRECTIONS = tuple(CubeDirection)


@lru_cache(maxsize=None)
def neighbours(cell: Cell, size: Cell) -> tuple[Cell, ...]:
    """The cells one move away, inside the cube."""
    return tuple(near for near in (step(cell, way) for way in DIRECTIONS) if in_bounds(near, size))


@dataclass(frozen=True)
class Paths:
    distance: dict[Cell, int]
    # Bit i set means DIRECTIONS[i] starts a shortest path to the cell.
    first_moves: dict[Cell, int]

    def starts_with(self, cell: Cell, index: int) -> bool:
        return bool(self.first_moves.get(cell, 0) >> index & 1)


def paths_from(head: Cell, size: Cell, blocked: set[Cell]) -> Paths:
    """Every cell reachable from `head` without entering `blocked`."""
    distance = {head: 0}
    first_moves = {}
    for index, direction in enumerate(DIRECTIONS):
        near = step(head, direction)
        if in_bounds(near, size) and near not in blocked:
            distance[near] = 1
            first_moves[near] = 1 << index
    _spread(list(first_moves), size, blocked, distance, first_moves)
    return Paths(distance, first_moves)


def _spread(frontier: list, size: Cell, blocked: set, distance: dict, first_moves: dict) -> None:
    """Breadth-first by layers, so a cell has collected the first moves of
    every shortest path into it before it passes them on."""
    steps = 1
    while frontier:
        steps += 1
        layer: list[Cell] = []
        for cell in frontier:
            _reach(cell, size, blocked, distance, first_moves, steps, layer)
        frontier = layer


def _reach(cell, size, blocked, distance, first_moves, steps, layer) -> None:
    moves = first_moves[cell]
    for near in neighbours(cell, size):
        known = distance.get(near)
        if known == steps:
            first_moves[near] |= moves
        elif known is None and near not in blocked:
            distance[near] = steps
            first_moves[near] = moves
            layer.append(near)


def room(start: Cell, size: Cell, blocked: set[Cell], enough: int) -> int:
    """How many cells can be reached from `start`, counting no further than
    `enough` -- in a cube the answer is nearly always "plenty"."""
    seen = {start}
    stack = [start]
    while stack and len(seen) < enough:
        fresh = set(neighbours(stack.pop(), size)) - blocked - seen
        seen.update(fresh)
        stack.extend(fresh)
    return min(len(seen), enough)

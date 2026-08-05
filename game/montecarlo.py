"""Monte Carlo rollout simulation: for a candidate first move, play out
many random full games forward and see how they tend to go. Purely a
planning tool -- everything here runs against a simulated copy of the
board; it never touches the real game.

Two approximations, both necessary because a `your_turn` board snapshot
only says which cells are occupied, not the order from head to tail, and
says nothing about the opponent's strategy or how food will respawn:

- Body order is reconstructed by walking each snake's occupied cells as a
  connected chain outward from its head (a real snake's body never
  overlaps itself, so this is normally exact, not approximate, whenever
  the body really is a simple path -- which it always is in practice).
- The opponent, and both snakes on every turn after the first, move by
  mostly heading for the nearest food (safety permitting), occasionally
  picking a random safe direction instead -- see `GREEDY_MOVE_PROBABILITY`.
  Comparing real logged losses against replayed strategies showed a plain
  uniform-random opponent isn't a useful stand-in: real opponents visibly
  play with purpose (racing for food, avoiding collisions), and a rollout
  that assumes otherwise underestimates how much danger a competitive
  opponent actually poses. This is still a guess, not their real
  strategy, so it keeps some randomness rather than committing to one
  fixed, fully-predictable script. Food already on the board can be eaten
  during a rollout; no new food spawns.
"""
from __future__ import annotations

import random
from enum import Enum

from game.board import Board
from game.direction import Direction, step

GREEDY_MOVE_PROBABILITY = 0.8


class Outcome(Enum):
    WIN = "win"
    LOSS = "loss"
    DRAW = "draw"
    SURVIVED = "survived"


def approximate_body_order(
    head: tuple[int, int], occupied: frozenset[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Best-effort head-to-tail ordering of a snake's body cells."""
    order = [head]
    visited = {head}
    frontier = [head]
    while frontier:
        row, col = frontier.pop()
        for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            neighbor = (row + d_row, col + d_col)
            if neighbor in occupied and neighbor not in visited:
                visited.add(neighbor)
                order.append(neighbor)
                frontier.append(neighbor)
    # Cells this walk couldn't reach (shouldn't happen for a real,
    # non-overlapping snake body) still count as body -- tack them onto
    # the tail end rather than silently dropping them.
    order.extend(cell for cell in occupied if cell not in visited)
    return order


def _rollout_move(
    board: Board,
    body: list[tuple[int, int]],
    other_body: list[tuple[int, int]] | None,
    food: frozenset[tuple[int, int]],
    rng: random.Random,
) -> Direction:
    """Mostly heads for the nearest food, safety permitting; otherwise (or
    the rest of the time) picks a random safe direction, so repeated
    rollouts keep sampling different plausible futures."""
    head = body[0]
    blocked = set(body) | (set(other_body) if other_body is not None else set())
    safe = [d for d in Direction if board.in_bounds(*step(head, d)) and step(head, d) not in blocked]
    if not safe:
        return rng.choice(list(Direction))

    if food and rng.random() < GREEDY_MOVE_PROBABILITY:
        target = min(food, key=lambda pos: _manhattan(head, pos))
        return min(safe, key=lambda d: _manhattan(step(head, d), target))

    return rng.choice(safe)


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _play_round(
    board: Board,
    my_body: list[tuple[int, int]],
    opp_body: list[tuple[int, int]] | None,
    food: frozenset[tuple[int, int]],
    my_direction: Direction,
    opp_direction: Direction | None,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]] | None, frozenset[tuple[int, int]], bool, bool]:
    """Simulate one simultaneous round of movement. Returns (new_my_body,
    new_opp_body, new_food, my_died, opp_died)."""
    my_new_head = step(my_body[0], my_direction)
    my_grows = my_new_head in food
    my_after_tail = set(my_body) if my_grows else set(my_body[:-1])

    opp_new_head = None
    opp_grows = False
    opp_after_tail: set[tuple[int, int]] = set()
    if opp_body is not None:
        opp_new_head = step(opp_body[0], opp_direction)
        opp_grows = opp_new_head in food
        opp_after_tail = set(opp_body) if opp_grows else set(opp_body[:-1])

    my_died = not board.in_bounds(*my_new_head) or my_new_head in my_after_tail or my_new_head in opp_after_tail
    opp_died = False
    if opp_body is not None:
        opp_died = (
            not board.in_bounds(*opp_new_head)
            or opp_new_head in opp_after_tail
            or opp_new_head in my_after_tail
        )
        if my_new_head == opp_new_head:
            my_died = opp_died = True

    new_food = food - {my_new_head} - ({opp_new_head} if opp_new_head is not None else set())
    new_my_body = [my_new_head] + (my_body if my_grows else my_body[:-1])
    new_opp_body = [opp_new_head] + (opp_body if opp_grows else opp_body[:-1]) if opp_body is not None else None

    return new_my_body, new_opp_body, new_food, my_died, opp_died


def simulate_rollout(
    board: Board,
    my_body: list[tuple[int, int]],
    opp_body: list[tuple[int, int]] | None,
    food: frozenset[tuple[int, int]],
    first_move: Direction,
    max_depth: int,
    rng: random.Random,
) -> Outcome:
    """Play `first_move`, then mostly-food-seeking moves for both snakes,
    for up to `max_depth` rounds -- stopping as soon as either snake dies."""
    my_direction = first_move
    for turn in range(max_depth):
        opp_direction = _rollout_move(board, opp_body, my_body, food, rng) if opp_body is not None else None

        my_body, opp_body, food, my_died, opp_died = _play_round(
            board, my_body, opp_body, food, my_direction, opp_direction
        )

        if my_died and opp_died:
            return Outcome.DRAW
        if my_died:
            return Outcome.LOSS
        if opp_died:
            return Outcome.WIN

        if turn + 1 < max_depth:
            my_direction = _rollout_move(board, my_body, opp_body, food, rng)

    return Outcome.SURVIVED

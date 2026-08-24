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
from dataclasses import dataclass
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
        for neighbor in _neighbors(row, col):
            if _is_unvisited_body_cell(neighbor, occupied, visited):
                visited.add(neighbor)
                order.append(neighbor)
                frontier.append(neighbor)
    # Cells this walk couldn't reach (shouldn't happen for a real,
    # non-overlapping snake body) still count as body -- tack them onto
    # the tail end rather than silently dropping them.
    order.extend(_unvisited(occupied, visited))
    return order


def _unvisited(
    cells: frozenset[tuple[int, int]], visited: set[tuple[int, int]]
) -> list[tuple[int, int]]:
    return [cell for cell in cells if cell not in visited]


def _neighbors(row: int, col: int) -> tuple[tuple[int, int], ...]:
    return ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))


def _is_unvisited_body_cell(
    cell: tuple[int, int], occupied: frozenset[tuple[int, int]], visited: set[tuple[int, int]]
) -> bool:
    return cell in occupied and cell not in visited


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
    safe = _safe_rollout_directions(board, head, body, other_body)
    if not safe:
        return rng.choice(list(Direction))

    if _should_seek_food(food, rng):
        return _move_toward_food(safe, head, food)

    return rng.choice(safe)


def _safe_rollout_directions(
    board: Board,
    head: tuple[int, int],
    body: list[tuple[int, int]],
    other_body: list[tuple[int, int]] | None,
) -> list[Direction]:
    blocked = set(body) | (set(other_body) if other_body is not None else set())
    return [d for d in Direction if board.in_bounds(*step(head, d)) and step(head, d) not in blocked]


def _should_seek_food(food: frozenset[tuple[int, int]], rng: random.Random) -> bool:
    return bool(food) and rng.random() < GREEDY_MOVE_PROBABILITY


def _move_toward_food(
    safe: list[Direction], head: tuple[int, int], food: frozenset[tuple[int, int]]
) -> Direction:
    target = min(food, key=lambda pos: _manhattan(head, pos))
    return min(safe, key=lambda d: _manhattan(step(head, d), target))


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass
class _NextState:
    """One snake's result of taking its next step: its old body (for
    re-growing/shrinking), the cell its head lands on, whether it just
    ate (so its tail doesn't shrink this round), and the cells its body
    occupies *after* that tail update -- what the other snake's head
    must avoid landing on."""

    old_body: list[tuple[int, int]]
    new_head: tuple[int, int]
    grows: bool
    after_tail: set[tuple[int, int]]


def _advance(
    body: list[tuple[int, int]], direction: Direction, food: frozenset[tuple[int, int]]
) -> _NextState:
    new_head = step(body[0], direction)
    grows = new_head in food
    after_tail = set(body) if grows else set(body[:-1])
    return _NextState(old_body=body, new_head=new_head, grows=grows, after_tail=after_tail)


def _died(board: Board, mover: _NextState, blocker_after_tail: set[tuple[int, int]]) -> bool:
    return (
        not board.in_bounds(*mover.new_head)
        or mover.new_head in mover.after_tail
        or mover.new_head in blocker_after_tail
    )


def _resolve_collisions(
    board: Board, my_next: _NextState, opp_next: _NextState | None
) -> tuple[bool, bool]:
    opp_after_tail = opp_next.after_tail if opp_next is not None else set()
    my_died = _died(board, my_next, opp_after_tail)

    opp_died = False
    if opp_next is not None:
        opp_died = _died(board, opp_next, my_next.after_tail)
        if my_next.new_head == opp_next.new_head:
            my_died = opp_died = True

    return my_died, opp_died


def _remaining_food(
    food: frozenset[tuple[int, int]], my_next: _NextState, opp_next: _NextState | None
) -> frozenset[tuple[int, int]]:
    eaten = {my_next.new_head}
    if opp_next is not None:
        eaten.add(opp_next.new_head)
    return food - eaten


def _grown_body(next_state: _NextState) -> list[tuple[int, int]]:
    return [next_state.new_head] + (
        next_state.old_body if next_state.grows else next_state.old_body[:-1]
    )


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
    my_next = _advance(my_body, my_direction, food)
    opp_next = _advance(opp_body, opp_direction, food) if opp_body is not None else None

    my_died, opp_died = _resolve_collisions(board, my_next, opp_next)

    new_food = _remaining_food(food, my_next, opp_next)
    new_my_body = _grown_body(my_next)
    new_opp_body = _grown_body(opp_next) if opp_next is not None else None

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

        outcome = _round_outcome(my_died, opp_died)
        if outcome is not None:
            return outcome

        if turn + 1 < max_depth:
            my_direction = _rollout_move(board, my_body, opp_body, food, rng)

    return Outcome.SURVIVED


def _round_outcome(my_died: bool, opp_died: bool) -> Outcome | None:
    """`None` when neither snake died -- the rollout keeps going."""
    if my_died and opp_died:
        return Outcome.DRAW
    if my_died:
        return Outcome.LOSS
    if opp_died:
        return Outcome.WIN
    return None

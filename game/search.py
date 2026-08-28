"""Two-ply search: our move, then the opponent's reply, scored by an
evaluation of the position that results -- rather than by a one-step
heuristic applied to the current board.

Everything else in this package judges a move against the board as it
stands right now. `bot.strategy._Approach` picks the move that gets
closest to a food target; `game.safety` refuses the ones that leave us
without room once the opponent has had their turn. Neither can see a move
whose cost only shows up *after* the opponent answers -- the food we take
that hands them the better half of the board, or the corridor that is
still fine until they step to its mouth and we have already committed.

So: play each of our safe moves, let the opponent answer, and score the
board that comes out. The evaluation is three terms, all in points so
they can be added to the +100 a piece of food is actually worth:

* how far we still are from the best food target (`STEP_COST` per step),
* how much of the board we reach before the opponent does (territory),
* how much room we have left, with a pocket too small for our own body
  scored as the death it is: a snake's tail advances every move but its
  length only ever goes up (it grows when it eats and never shrinks), so
  a region at least as large as the body can be circled indefinitely and
  one smaller than the body cannot be got back out of.

The opponent's reply is blended rather than minimised: `PESSIMISM` 0.15
mostly assumes an ordinary reply and only partly the worst one. Assuming
the worst outright (1.0) plays far too timidly -- it scored ~52% against
the previous bot where 0.15-0.2 scores ~57% -- because on an open board
there is almost always *some* reply that looks bad for us, and refusing
every move that has one means refusing to play.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board
from game.direction import Direction, step
from game.montecarlo import approximate_body_order
from game.safety import SafetyContext

Cell = tuple[int, int]

# Points, to match the server's own scale: a piece of food is 100, and
# dying costs 500 while paying the survivor 1000 (see `training.arena`).
FOOD_SCORE = 100.0
DEATH_SCORE = -1500.0
KILL_SCORE = 1500.0

# Weights, tuned over ~500-game matches per setting against every other
# strategy in this repository. The search beats the one-step version at
# every setting tried once the two bugs in its first draft were fixed --
# it scored an unfittable pocket as a mild dent instead of a death, and
# it let the head move onto the cell our own tail is vacating. Whether
# the server actually allows that tail-follow is unknown: it never
# happens once in 17,861 logged chances, which says only that no bot in
# the field tries it. Treating the tail as solid (`Position.blocked`,
# and `training.arena` likewise) is the conservative reading -- at worst
# it costs us a legal move in a tight spot, where the alternative is
# discovering the hard way that it was a wall.
#
# The ranking between the top handful of settings is inside the noise of
# 500 games; these are simply the best of them.
STEP_COST = 6.0
TERRITORY_WEIGHT = 55.0
SPACE_WEIGHT = 100.0
PESSIMISM = 0.15

_UNREACHABLE = float("inf")


@dataclass(frozen=True)
class Position:
    """A board plus both snakes, cheap enough to rebuild a few dozen times
    a turn. Bodies are head-first; `theirs` is None once the opponent is
    gone."""

    board: Board
    mine: tuple[Cell, ...]
    theirs: tuple[Cell, ...] | None
    food: frozenset[Cell]

    @property
    def blocked(self) -> frozenset[Cell]:
        return frozenset(self.mine) | frozenset(self.theirs or ())

    @classmethod
    def from_context(cls, context: SafetyContext) -> "Position":
        opponent = context.opponent
        return cls(
            board=context.board,
            mine=tuple(approximate_body_order(context.me.head, context.me.occupied)),
            theirs=(
                tuple(approximate_body_order(opponent.head, opponent.occupied))
                if opponent
                else None
            ),
            food=frozenset(context.board.food_positions()),
        )


def _stepped(body: tuple[Cell, ...], direction: Direction, food: frozenset[Cell]) -> tuple[tuple[Cell, ...], bool]:
    """The body after moving one step, and whether that step ate.

    The tail cell is released on an ordinary move and kept when the step
    eats -- which is the only way a snake ever gets longer here. Length
    is therefore always 3 + whatever it has eaten, confirmed against
    every logged match.
    """
    head = step(body[0], direction)
    ate = head in food
    return ((head,) + body if ate else (head,) + body[:-1]), ate


class TwoPlySearch:
    """Picks a move by playing it, letting the opponent answer, and
    scoring the result -- see the module docstring for the terms."""

    def __init__(
        self,
        step_cost: float = STEP_COST,
        territory_weight: float = TERRITORY_WEIGHT,
        space_weight: float = SPACE_WEIGHT,
        pessimism: float = PESSIMISM,
    ):
        self._step_cost = step_cost
        self._territory_weight = territory_weight
        self._space_weight = space_weight
        self._pessimism = pessimism

    def best_move(self, context: SafetyContext) -> Direction:
        """The highest-scoring of `context.safe_moves`. Callers handle the
        case where nothing is safe -- by then every move is equally lost."""
        position = Position.from_context(context)
        return max(context.safe_moves, key=lambda d: self._value(position, d))

    def _value(self, position: Position, direction: Direction) -> float:
        """What `direction` is worth. Only ever called for a direction in
        `SafetyContext.safe_moves`, so the move itself can't be the fatal
        one -- `Position.blocked` is the same set `safe_moves` filtered on."""
        mine, ate = _stepped(position.mine, direction, position.food)
        gained = FOOD_SCORE if ate else 0.0
        after = Position(position.board, mine, position.theirs, position.food - {mine[0]})
        if position.theirs is None:
            return gained + self._evaluate(after)
        return gained + self._reply_value(after)

    def _reply_value(self, position: Position) -> float:
        """What the position is worth once the opponent has answered."""
        outcomes = [self._after_reply(position, d) for d in Direction]
        outcomes = [value for value in outcomes if value is not None]
        if not outcomes:
            return KILL_SCORE  # every reply available to them is fatal
        worst = min(outcomes)
        typical = sum(outcomes) / len(outcomes)
        return self._pessimism * worst + (1 - self._pessimism) * typical

    def _after_reply(self, position: Position, direction: Direction) -> float | None:
        """`None` for a reply that kills the opponent -- they won't play it."""
        theirs, _ = _stepped(position.theirs, direction, position.food)
        blocked = frozenset(position.mine) | frozenset(position.theirs[:-1])
        if _dies(position.board, theirs[0], blocked):
            return None
        return self._evaluate(
            Position(position.board, position.mine, theirs, position.food - {theirs[0]})
        )

    def _evaluate(self, position: Position) -> float:
        board, blocked = position.board, position.blocked
        reach = board.distances_from(position.mine[0], blocked)
        if len(reach) < len(position.mine):
            return _doomed(len(reach), len(position.mine))

        cells = max(board.height * board.width, 1)
        return (
            -self._step_cost * _distance_to_food(position, reach, blocked)
            + self._territory_weight * _territory(position, reach, blocked) / cells
            + self._space_weight * len(reach) / cells
        )


def _dies(board: Board, head: Cell, blocked: frozenset[Cell]) -> bool:
    return not board.in_bounds(*head) or head in blocked


def _doomed(space: int, length: int) -> float:
    """A pocket with fewer free cells than our body has cells is one we
    cannot fit back out of, however we coil: score it as the death it is,
    scaled by how close to fitting it was so that a nearly-big-enough
    pocket still beats walking straight into a wall."""
    return DEATH_SCORE * (1 - space / length)


def _distance_to_food(position: Position, reach: dict[Cell, int], blocked: frozenset[Cell]) -> int:
    """Steps to the food worth heading for, reusing the same race-aware,
    chain-aware target selection the one-step strategies use."""
    from bot.strategy import _best_food_target  # circular at module level

    head = position.mine[0]
    their_head = position.theirs[0] if position.theirs else None
    target = _best_food_target(position.board, head, their_head, blocked)
    if target is None:
        return 0
    return reach.get(target, position.board.height + position.board.width)


def _territory(position: Position, reach: dict[Cell, int], blocked: frozenset[Cell]) -> int:
    """Cells we'd get to strictly sooner than the opponent would.

    Food spawns uniformly at random and is replaced the moment it's
    eaten, so over a whole game a snake's share of the food is roughly
    its share of the board by this measure -- which is why it's worth
    points here and not just a tiebreak.
    """
    if position.theirs is None:
        return len(reach)
    theirs = position.board.distances_from(position.theirs[0], blocked)
    return sum(1 for cell, steps in reach.items() if steps < theirs.get(cell, _UNREACHABLE))

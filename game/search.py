"""Three-ply search: our move, the opponent's reply, our follow-up, and
then an evaluation of the position that results -- rather than a one-step
heuristic applied to the current board.

Everything else in this package judges a move against the board as it
stands right now. `bot.strategy._Approach` picks the move that gets
closest to a food target; `game.safety` refuses the ones that leave us
without room once the opponent has had their turn. Neither can see a move
whose cost only shows up *after* the opponent answers -- the food we take
that hands them the better half of the board, or the corridor that is
still fine until they step to its mouth and we have already committed.

So: play each of our safe moves, let the opponent answer, play our own
best follow-up, and score the board that comes out. Food eaten anywhere
in that tree is worth `FOOD_SCORE`, ours positive and theirs negative,
and the position it leaves behind is worth three terms:

* what the food still on the board is worth to us (`FOOD_WEIGHT`,
  discounted `FOOD_DECAY` per step away, counting only the pieces we
  would reach before the opponent does),
* how much of the board we reach before the opponent does (territory),
* how much room we have left, with a pocket too small for our own body
  scored as the death it is: a snake's tail advances every move but its
  length only ever goes up (it grows when it eats and never shrinks), so
  a region at least as large as the body can be circled indefinitely and
  one smaller than the body cannot be got back out of.

The third ply is what catches a trap whose jaws close further out than
the opponent's immediate answer. The one real death in the September logs
(16x12, turn 81) is exactly that shape: every turn from 76 to 80 showed a
comfortable 153-160 cells of survivable space, and then a single opponent
move took it to 7 by sealing the one exit. Two plies could not see it
coming; searching one move further cuts our own deaths roughly in half --
22 against 42 over 700 games head-to-head, 16 against 72 versus
`GreedyStrategy` -- for about 2.6x the time (10 ms a turn on the logged
boards, 24 ms worst case on a 20x20, against a budget of seconds).

The opponent's reply is blended rather than minimised: `PESSIMISM` 0.15
mostly assumes an ordinary reply and only partly the worst one. Assuming
the worst outright plays too timidly, because on an open board there is
almost always *some* reply that looks bad for us, and refusing every move
that has one means refusing to play. Sweeping it (0.0 and 0.30, 200 games
each) moves nothing: both land within a point of the 50% a no-op scores,
so 0.15 stays for want of a reason to change it.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.bodies import Body, order_body
from game.board import Board
from game.direction import Direction, step
from game.safety import SafetyContext

Cell = tuple[int, int]

# Points, to match the server's own scale: a piece of food is 100, and
# dying costs 500 while paying the survivor 1000 (see `training.arena`).
FOOD_SCORE = 100.0
DEATH_SCORE = -1500.0
KILL_SCORE = 1500.0

# Weights, tuned over 200- to 800-game matches per setting against a
# frozen copy of the bot they were meant to beat. The search beats the
# one-step version at every setting tried once the two bugs in its first
# draft were fixed -- it scored an unfittable pocket as a mild dent
# instead of a death, and it let the head move onto the cell our own tail
# is vacating. Whether the server actually allows that tail-follow is
# unknown: it never happens once in 17,861 logged chances, which says
# only that no bot in the field tries it. Treating the tail as solid
# (`Position.blocked`, and `training.arena` likewise) is the conservative
# reading -- at worst it costs us a legal move in a tight spot, where the
# alternative is discovering the hard way that it was a wall.
#
# `FOOD_DECAY` is the one setting the ranking is really sensitive to:
# over 800 games apiece, 0.75 scores 60.6% and 0.80 scores 62.9%, against
# the 50.1% an unchanged copy scores. Territory and space were swept in
# the same round and are a plateau -- 20/35/55/70/85/110 for territory
# and 60/100/150 for space all land inside the noise of each other.
FOOD_WEIGHT = 100.0
FOOD_DECAY = 0.80
TERRITORY_WEIGHT = 55.0
SPACE_WEIGHT = 100.0
PESSIMISM = 0.15

_UNREACHABLE = float("inf")


@dataclass(frozen=True)
class Position:
    """A board plus both snakes, cheap enough to rebuild a few dozen times
    a turn. `theirs` is None once the opponent is gone."""

    board: Board
    mine: Body
    theirs: Body | None
    food: frozenset[Cell]

    @property
    def blocked(self) -> frozenset[Cell]:
        return frozenset(self.mine) | frozenset(self.theirs or ())

    @classmethod
    def from_context(cls, context: SafetyContext) -> "Position":
        opponent = context.opponent
        return cls(
            board=context.board,
            mine=order_body(context.me.head, context.me.occupied),
            theirs=order_body(opponent.head, opponent.occupied) if opponent else None,
            food=frozenset(context.board.food_positions()),
        )


def _stepped(body: Body, direction: Direction, food: frozenset[Cell]) -> tuple[Body, bool]:
    """The body after moving one step, and whether that step ate.

    The tail cell is released on an ordinary move and kept when the step
    eats -- the only way a snake ever gets longer here -- except that a
    body whose ordering wasn't forced by the board keeps every cell, since
    we don't know which one the tail is (see `game.bodies`).
    """
    head = step(body.head, direction)
    ate = head in food
    return body.stepped(head, ate), ate


class ThreePlySearch:
    """Picks a move by playing it, letting the opponent answer, playing
    our own best follow-up, and scoring the result -- see the module
    docstring for the terms."""

    def __init__(
        self,
        food_weight: float = FOOD_WEIGHT,
        food_decay: float = FOOD_DECAY,
        territory_weight: float = TERRITORY_WEIGHT,
        space_weight: float = SPACE_WEIGHT,
        pessimism: float = PESSIMISM,
    ):
        self._food_weight = food_weight
        self._food_decay = food_decay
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
        after = Position(position.board, mine, position.theirs, position.food - {mine.head})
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
        theirs, ate = _stepped(position.theirs, direction, position.food)
        blocked = frozenset(position.mine) | frozenset(theirs.cells[1:])
        if _dies(position.board, theirs.head, blocked):
            return None
        answered = Position(
            position.board, position.mine, theirs, position.food - {theirs.head}
        )
        taken = FOOD_SCORE if ate else 0.0
        return self._our_best(answered) - taken

    def _our_best(self, position: Position) -> float:
        """The third ply: the best we can do once they have answered.

        No legal follow-up at all means the reply killed us, which is the
        whole point of looking this far -- score it as the death it is
        rather than as the position we were standing in.
        """
        values = [gained + self._evaluate(nxt) for gained, nxt in self._follow_ups(position)]
        return max(values) if values else DEATH_SCORE

    def _follow_ups(self, position: Position):
        """Every position our own next move could reach from here, paired
        with what that move eats on the way."""
        board, blocked = position.board, position.blocked
        for direction in Direction:
            mine, ate = _stepped(position.mine, direction, position.food)
            if _dies(board, mine.head, blocked):
                continue
            gained = FOOD_SCORE if ate else 0.0
            yield gained, Position(board, mine, position.theirs, position.food - {mine.head})

    def _evaluate(self, position: Position) -> float:
        board, blocked = position.board, position.blocked
        reach = board.distances_from(position.mine.head, blocked)
        if len(reach) < len(position.mine):
            return _doomed(len(reach), len(position.mine))

        cells = max(board.height * board.width, 1)
        return (
            self._food_weight * _food_value(position, reach, blocked, self._food_decay)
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


def _food_value(
    position: Position, reach: dict[Cell, int], blocked: frozenset[Cell], decay: float
) -> float:
    """What the food still on the board is worth from here: every piece we
    would reach before the opponent does, discounted `decay` per step away.

    This used to be the distance to a single target, re-chosen at every
    leaf, which cost three separate things. Candidate moves were scored
    against *different* targets, so a move could come out ahead purely by
    giving up on the far food and measuring something nearer; two pieces
    side by side counted no more than one; and the target selection falls
    back to any reachable food when nothing is winnable, so we chased
    pieces the opponent was always going to reach first. In the logged
    losses we converted 16.9% of the food the opponent was nearer to, and
    only 77.1% of the food *we* were nearer to, against 89.4% in the wins.

    Summing over the food instead scores 62.9% and 64.6% across two
    800-game runs on separate seeds, where an unchanged copy scores 50.1%,
    and it holds against the other strategies here as well: greedy 58.5%
    -> 74.5%, trap 68.5% -> 82.0%, lookahead 60.5% -> 77.5%.
    """
    if not position.food:
        return 0.0
    theirs = _their_distances(position, blocked)
    return sum(decay ** reach[cell] for cell in position.food if _ours(cell, reach, theirs))


def _their_distances(position: Position, blocked: frozenset[Cell]) -> dict[Cell, int]:
    if position.theirs is None:
        return {}
    return position.board.distances_from(position.theirs.head, blocked)


def _ours(food: Cell, reach: dict[Cell, int], theirs: dict[Cell, int]) -> bool:
    """Food we reach strictly sooner than the opponent would. A position is
    scored with the opponent to move, so a tie there goes to them."""
    steps = reach.get(food)
    return steps is not None and steps < theirs.get(food, _UNREACHABLE)


def _territory(position: Position, reach: dict[Cell, int], blocked: frozenset[Cell]) -> int:
    """Cells we'd get to strictly sooner than the opponent would.

    Food spawns uniformly at random and is replaced the moment it's
    eaten, so over a whole game a snake's share of the food is roughly
    its share of the board by this measure -- which is why it's worth
    points here and not just a tiebreak.
    """
    if position.theirs is None:
        return len(reach)
    theirs = position.board.distances_from(position.theirs.head, blocked)
    return sum(1 for cell, steps in reach.items() if steps < theirs.get(cell, _UNREACHABLE))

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
best follow-up, and score the board that comes out. A bite taken anywhere
in that tree is scored by `game.sequence` -- `digit * 100` for the one
digit we are allowed to eat, minus 500 for any of the other four -- and
the position it leaves behind is worth three terms:

* what the best run of bites on the board is worth (`game.chain`, each
  bite discounted `FOOD_DECAY` per step away),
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

from dataclasses import dataclass, replace

from game.bodies import Body, order_body
from game.chain import DEFAULT_DECAY, best_chain
from game.board import Board
from game.direction import Direction, step
from game.safety import SafetyContext
from game.sequence import FIRST_WANTED, after_eating, score_for

Cell = tuple[int, int]

# Points, to match the server's own scale: dying costs 500 and pays the
# survivor 1000 (see `training.arena`), so a death swings 1500. What a
# bite is worth is `game.sequence`'s business now, not a constant here:
# it runs from +900 for a wanted 9 down to -500 for anything unwanted.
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
# `FOOD_WEIGHT` is not a free parameter, whatever its name suggests: the
# food term is denominated in real points now (`game.chain` values a run
# at what its bites pay), and so is the score `_advanced` hands out when
# the search actually takes one. Scaling one and not the other prices
# *approaching* a run differently from *eating* it, and the bot plays the
# difference. At 2.0 it hovers next to food it never takes -- 0.19 right
# bites a game against a mean score of -161, where 1.0 scores 3.28 and
# +1348. At 0.5 it under-rates the approach and eats 0.48. Leave it at 1.
#
# Territory and space were re-swept under the numbered rules, 200 games
# apiece against `GreedyStrategy`. Space is flat (0: 82.0%, 100: 81.5%,
# 300: 81.2%) and 100 is kept for want of a reason to move it. Territory
# is flat downward and steeply bad upward -- 0: 81.5%, 55: 81.5%,
# 200: 70.5%, 600: 65.0% -- because a big territory term crowds out the
# food term it is now denominated against. 0 scores the same and eats
# slightly more, but that is measured against an opponent who doesn't
# contest space; 55 is kept as the reading that doesn't overfit to it.
FOOD_WEIGHT = 1.0
FOOD_DECAY = DEFAULT_DECAY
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
    food: tuple[tuple[Cell, int], ...]  # (cell, digit), frozen so Position stays hashable
    wanted: int = FIRST_WANTED
    theirs_wanted: int = FIRST_WANTED

    @property
    def blocked(self) -> frozenset[Cell]:
        return frozenset(self.mine) | frozenset(self.theirs or ())

    @property
    def digits(self) -> dict[Cell, int]:
        return dict(self.food)

    def without(self, cell: Cell) -> tuple[tuple[Cell, int], ...]:
        """The food left once whatever is on `cell` has been eaten."""
        return tuple((pos, digit) for pos, digit in self.food if pos != cell)

    @classmethod
    def from_context(cls, context: SafetyContext, wanted: int | None = None) -> "Position":
        opponent = context.opponent
        return cls(
            board=context.board,
            mine=order_body(context.me.head, context.me.occupied),
            theirs=order_body(opponent.head, opponent.occupied) if opponent else None,
            food=tuple(sorted(context.board.food_digits().items())),
            wanted=context.wanted if wanted is None else wanted,
            theirs_wanted=context.their_wanted,
        )

    def replacing(self, **changes) -> "Position":
        """A copy with some fields swapped -- the bookkeeping every ply does."""
        return replace(self, **changes)


def _stepped(
    body: Body, direction: Direction, food: dict[Cell, int]
) -> tuple[Body, int | None]:
    """The body after moving one step, and the digit that step ate (None
    if it ate nothing).

    The tail cell is released on an ordinary move and kept when the step
    eats -- the only way a snake ever gets longer here -- except that a
    body whose ordering wasn't forced by the board keeps every cell, since
    we don't know which one the tail is (see `game.bodies`). A wrong digit
    is still swallowed, so it still grows us; it just costs 500 points.
    """
    head = step(body.head, direction)
    eaten = food.get(head)
    return body.stepped(head, eaten is not None), eaten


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

    def best_move(self, context: SafetyContext, wanted: int = FIRST_WANTED) -> Direction:
        """The highest-scoring move. Callers handle the case where nothing
        survives -- by then every move is equally lost.

        Ranged over `survivable_moves` rather than `safe_moves`, which is
        the one place that distinction matters: `safe_moves` strikes off
        bites on digits we don't want, because the tactics that can't
        reason about food would otherwise walk onto them for a cell of
        room. This can reason about them -- a wrong bite is priced at its
        real -500 by `_advanced` -- and paying that 500 to step the cycle
        onto a digit the board actually holds is the whole of `game.chain`.
        """
        position = Position.from_context(context, wanted)
        return max(context.survivable_moves, key=lambda d: self._value(position, d))

    def _value(self, position: Position, direction: Direction) -> float:
        """What `direction` is worth. Only ever called for a direction in
        `SafetyContext.safe_moves`, so the move itself can't be the fatal
        one -- `Position.blocked` is the same set `safe_moves` filtered on."""
        gained, after = self._advanced(position, direction)
        if position.theirs is None:
            return gained + self._evaluate(after)
        return gained + self._reply_value(after)

    def _advanced(self, position: Position, direction: Direction) -> tuple[float, Position]:
        """Our move: what it scores, and the position it leaves.

        Scoring is `game.sequence`'s, so taking the wanted digit pays
        `digit * 100` and taking any other costs 500 -- and either way the
        cycle moves on, because a swallowed digit is gone from the board
        whether or not it was the one we wanted.
        """
        mine, eaten = _stepped(position.mine, direction, position.digits)
        if eaten is None:
            return 0.0, position.replacing(mine=mine)
        return float(score_for(eaten, position.wanted)), position.replacing(
            mine=mine,
            food=position.without(mine.head),
            wanted=after_eating(eaten, position.wanted),
        )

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
        """`None` for a reply that kills the opponent -- they won't play it.

Their bite is charged against us at what it pays *them*, which is
        knowable: both snakes start on the same digit and a side's score
        jump says exactly what it just ate, so `game.sequence` follows
        their cycle as precisely as ours.

        This is the half of opponent-cycle knowledge that does *not* show
        up in the arena -- over 600 games it scored 52.0% against a bot
        blind to their cycle, where blind-on-blind scores 52.3%. It is
        kept anyway, because without it the search is indifferent to the
        opponent scoring: when they take a piece we were both after, our
        run and theirs both fall to nothing and the position reads as
        fine, though they have just banked the points. Six hundred noisy
        games saying "no difference" is not evidence that being wrong
        about that is free. `_food_value`'s denial term is the half that
        does measure -- see there.
        """
        theirs, eaten = _stepped(position.theirs, direction, position.digits)
        blocked = frozenset(position.mine) | frozenset(theirs.cells[1:])
        if _dies(position.board, theirs.head, blocked):
            return None
        if eaten is None:
            return self._our_best(position.replacing(theirs=theirs))
        answered = position.replacing(
            theirs=theirs,
            food=position.without(theirs.head),
            theirs_wanted=after_eating(eaten, position.theirs_wanted),
        )
        return self._our_best(answered) - float(score_for(eaten, position.theirs_wanted))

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
        with what that move scores on the way."""
        board, blocked = position.board, position.blocked
        for direction in Direction:
            if _dies(board, step(position.mine.head, direction), blocked):
                continue
            yield self._advanced(position, direction)

    def _evaluate(self, position: Position) -> float:
        board, blocked = position.board, position.blocked
        reach = board.distances_from(position.mine.head, blocked)
        if len(reach) < len(position.mine):
            return _doomed(len(reach), len(position.mine))

        cells = max(board.height * board.width, 1)
        return (
            self._food_weight * _food_value(position, reach, self._food_decay)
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


def _food_value(position: Position, reach: dict[Cell, int], decay: float) -> float:
    """What the board's food is worth from here, ours minus theirs.

    Our own side is the best run of bites we could start (`game.chain`),
    discounted by how far off each one is -- what lets the search see that
    a 500-point bite it doesn't want is the entry fee for the three that
    follow.

    Theirs is subtracted because it is a real cost to us and, unlike the
    old unnumbered game, we can price it exactly. Both snakes begin on the
    same digit and a side's score jump says what it just ate, so
    `game.sequence` follows their cycle as surely as ours. Netting the two
    is what makes the bot *deny*: a piece only they want is worth taking
    off the board even at 500 to us, because it costs them the digit and
    strands their cycle until they pay to re-enter. No special case is
    needed for it -- a move that shortens their best run raises this term
    by exactly what the run was worth to them.

    Neither side is ever negative on its own: eating is a choice, so a run
    that would lose points is declined rather than scored as a bad board.
    """
    if not position.food:
        return 0.0
    ours = _run_value(position, position.wanted, position.mine.head, reach, decay)
    return ours - _their_run_value(position, decay)


def _their_run_value(position: Position, decay: float) -> float:
    if position.theirs is None:
        return 0.0
    theirs = position.board.distances_from(position.theirs.head, position.blocked)
    return _run_value(position, position.theirs_wanted, position.theirs.head, theirs, decay)


def _run_value(
    position: Position, wanted: int, head: Cell, reach: dict[Cell, int], decay: float
) -> float:
    chain = best_chain(position.digits, wanted, reach, decay)
    return chain.value if chain else 0.0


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

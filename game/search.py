"""Adversarial search: our move, the opponent's reply, our follow-up, and
-- as long as the clock allows -- their reply to that, and so on, before
an evaluation of the position that results, rather than a one-step
heuristic applied to the current board.

Three plies is the floor, not the depth. Each further round costs about
seven times the last (their replies times our follow-ups), and the bot
was spending twelve milliseconds of a budget measured in seconds, so
`best_move` searches three plies, times how long that took, and keeps
adding rounds while the next one is projected to fit `TIME_BUDGET`.

A round is never begun unless the round before it finished fast enough to
pay for it, which keeps the cost tied to how hard the board actually is
rather than to a fixed depth. The projection is not a guarantee, though,
and the comment on `ROUND_COST` says exactly how far it misses: it is set
at the 90th percentile of the measured cost, so one round in ten runs
over, and the tail of 20x20 play reaches 209 ms against a 120 ms budget.
Both numbers are far under any limit the server plausibly has, but a
guarantee is not what this is.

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

import time
from dataclasses import dataclass, replace

from game.bodies import Body, order_body
from game.chain import DEFAULT_DECAY, best_chain
from game.board import Board
from game.closeout import DEATH_SWING
from game.direction import Direction, step
from game.safety import SafetyContext
from game.walls import WALL_PENALTY, shrunk
from game.sequence import (
    FIRST_MULTIPLIER,
    FIRST_WANTED,
    MULTIPLIER_POINTS,
    WRONG_DIGIT,
    after_eating,
    after_pickup,
    score_for,
)

Cell = tuple[int, int]

# Points, to match the server's own scale: dying costs 500 and pays the
# survivor 1000 (see `training.arena`), so a death swings 1500. What a
# bite is worth is `game.sequence`'s business now, not a constant here:
# it runs from +900 for a wanted 9 down to -500 for anything unwanted.
#
# The swing is not the whole cost of dying, and under v4 it stopped being
# most of it. A death also forfeits every bite left in the match, and
# those are multiplied: at x1 a bite was 100 and the 1500 swing was
# fifteen of them, but at x10 a bite is 4550 and the swing is a third of
# one. Priced at the swing alone the bot will trade its life for a single
# digit and be right about the arithmetic, which is how it came to die
# twenty-odd times per 100 games against an opponent that dies five --
# while the board still showed it 230 free cells on the move before.
#
# `_death_score` therefore charges the swing plus the rest of the match,
# which is what `_remaining_food` measures -- over the whole move budget,
# deliberately, and not over the shorter run the multiplier is priced
# against (`_food_still_to_multiply`): the match a death forfeits is the
# whole one, however early it was going to end. `DEATH_SCORE` stays the
# floor it always was, for the places that have no position to hand.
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
# Territory and space were re-swept with the race model in place, 200
# games apiece against a frozen copy of the previous bot. Space is flat
# (100: 65.5%, 200: 66.0%) and 100 is kept for want of a reason to move
# it. Territory pays: 55 scores 65.5% with a margin of +527 and 14 deaths,
# 110 scores 71.0%, +660 and 9, 165 scores 68.8%, +659 and 9, 220 scores
# 68.0%, +807 and 10 -- a plateau from 110 up, inside which the bot eats
# more the heavier the term (6.5 bites a game at 55, 7.7 at 220), since
# owning ground is being placed for the digits to come. Against `greedy`
# 110 measures 85.5% and +1738 to 55's 84.0% and +1605, so it isn't
# bought at the beeliner's expense. 110 is the middle of the plateau and
# the setting with the fewest deaths, not its best single point.
#
# The old reading -- that territory above 55 was steeply bad -- was made
# with the 0.5-decay food term, worth a few points beyond six steps, which
# any territory term could crowd out. The race term is denominated in
# hundreds and holds its own.
FOOD_WEIGHT = 1.0
FOOD_DECAY = DEFAULT_DECAY
TERRITORY_WEIGHT = 110.0
SPACE_WEIGHT = 100.0
PESSIMISM = 0.15

# Charged at a leaf where our head has at most one exit the opponent
# can't step into first (`_exits`). Not a death -- the exit is real -- but
# a corridor they can herd us along, and the race-model bot's deaths were
# mostly that: an edge run with the opponent one row inside. Swept in the
# arena against the frozen bot; see docs/algoritmo.md.
CORRIDOR_WEIGHT = 40.0

# What one more step of score multiplier is worth, and therefore what a
# pickup on the board is worth: not its flat 50, but every digit we still
# have time to eat.
#
# The arithmetic is simple because the multiplier is linear. Going from x2
# to x3 adds one more copy of every future bite's face value, exactly as
# going from x1 to x2 does, so the gain does not depend on how high the
# multiplier already is -- only on how much game is left.
#
# Both rates are measured off the 14 logged v4 matches: 99 bites in 2163
# of our own moves is one every 21.8, and the digits actually eaten
# average 4.55, not the 4.3 of a uniform 1..9. They started at 15.0 and
# 430.0, fitted on pre-v4 arena play -- before a third of the bot's moves
# went on pickups, which is exactly what stretched the gap between bites.
#
# `PICKUP_WEIGHT` scales the estimate. 1.374 is the value that has always
# shipped, re-expressed for the corrected rates above -- only the product
# of the three matters, and 1.374/21.8*455 is 1.0/15.0*430 to four
# figures. Certain death still short-circuits ahead of the term
# (`_evaluate` returns before the terms are summed), so the weight only
# trades a pickup against risk, never against a known loss.
#
# Raising it was tried and rejected. Against `hungry` -- a copy of this
# bot differing only in this number -- 2.75 measured 52/56/55% over three
# seeds of 100 games against 51/55/55% for 1.374, a dead heat on win rate
# with a worse margin (+410 against +1125), and it cost ten points
# against `farmer` (83.3% against 93.3%). A single earlier run at 60.0%
# was an outlier; two more seeds did not reproduce it.
#
# What the higher weight did do is trade deaths for bites: 21/18 deaths
# instead of 23/7, and 5.1 bites a game instead of 6.6. The two cancel.
# That the bot dies three times as often as this opponent at the shipped
# weight is real and unexplained -- against `blind` it dies once or twice
# in 100 games, against `hungry` twenty-odd -- and it is the open lead,
# but paying for it in bites is not the way to collect it.
#
# One methodological note, because it cost a wrong answer: sweeping this
# against an opponent that does not contest pickups says nothing at all.
# Against `blind`, 1.0 and 2.0 measure identical, because we get the
# pickups either way. See docs/entrenamiento.md.
#
# The trap this module has fallen into twice, and did again here: a term
# for *approaching* a prize, with nothing crediting the prize once it is
# taken, makes the bot hover beside it collecting the promise. Priced that
# way, standing next to a pickup was worth 1838 and taking it worth 50,
# and the bot circled one for a whole game without touching it. So the
# multiplier it already holds is worth the same thing on every leaf
# (`_held_multiplier`): taking a pickup raises that term by exactly what
# the approach term was promising, and since the approach is discounted
# by distance while the holding is not, taking always beats waiting.
TURNS_PER_BITE = 21.8
AVERAGE_BITE_POINTS = 455.0
PICKUP_WEIGHT = 1.374

# How long a turn may take, in seconds, and what a further round costs as
# a multiple of the one before it.
#
# The server's real limit is unknown -- nothing in the logs is shaped like
# a timeout, and the bot had been answering in about twelve milliseconds
# -- so the budget is set an order of magnitude above what the bot has
# ever needed and still far under any plausible limit.
#
# `ROUND_COST` is measured, not guessed, over 492 sampled positions on
# 20x20 boards: a round costs 7.2x the last on average, 9.0x at the 90th
# percentile and 12.7x at the 99th. 9.0 is therefore a projection that is
# right nine times in ten and optimistic in the tail, which is where the
# overshoot comes from: across 12,000 turns of 20x20 play the mean turn
# took 35 ms, the 99th percentile 118 ms, and the single worst 209 ms.
# Raising this number buys a tighter ceiling at the cost of searching
# deep less often -- the budget is the knob to reach for first.
TIME_BUDGET = 0.120
ROUND_COST = 9.0

# How many extra rounds to consider, however fast the clock looks. Past
# this the leaf heuristic is being asked to judge positions a dozen moves
# out, which it was never fitted for.
MAX_ROUNDS = 3

_UNREACHABLE = float("inf")


@dataclass(frozen=True)
class Position:
    """A board plus both snakes, cheap enough to rebuild a few dozen times
    a turn. `theirs` is None once the opponent is gone."""

    board: Board
    mine: Body
    theirs: Body | None
    food: tuple[tuple[Cell, int], ...]  # (cell, digit), frozen so Position stays hashable
    pickups: frozenset[Cell] = frozenset()  # the `X` cells, a step of multiplier each
    walls: frozenset[Cell] = frozenset()  # the `#` cells; see `game.walls`
    wanted: int = FIRST_WANTED  # shared: one cycle, both snakes
    multiplier: int = FIRST_MULTIPLIER  # ours; every digit we eat pays this many times
    their_multiplier: int = FIRST_MULTIPLIER
    their_delay: int = 0  # turns the opponent is expected to keep stalling (`game.hesitation`)
    moves_left: int | None = None  # our moves left in the game; None for no horizon
    # Our score minus theirs, as the turn started. Deliberately *not*
    # updated ply by ply, even though the search already knows what every
    # move scores: it is a fact about the match, and holding it still is
    # what keeps `_held_multiplier` the same number on every leaf -- the
    # property that stops the pickup term being a promise the bot can
    # collect forever (see `TURNS_PER_BITE` above).
    lead: int = 0  # see `TurnState.lead`

    @property
    def blocked(self) -> frozenset[Cell]:
        """Cells no snake can stand on. The `#` belongs here -- walking at
        one leaves us where we are -- even though, unlike a body, it does
        not kill and it will not be there for long (`game.walls`)."""
        return frozenset(self.mine) | frozenset(self.theirs or ()) | self.walls

    @property
    def fines(self) -> frozenset[Cell]:
        """The digits neither snake may eat: a 500-point fine to land on,
        and no way through -- see `Board.distances_from`'s `terminal`."""
        return frozenset(cell for cell, digit in self.food if digit != self.wanted)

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
            pickups=frozenset(context.board.multiplier_positions()),
            walls=context.walls,
            wanted=context.wanted if wanted is None else wanted,
            multiplier=context.multiplier,
            their_multiplier=context.their_multiplier,
            their_delay=context.their_delay,
            moves_left=context.moves_left,
            lead=context.lead,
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


class Search:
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
        corridor_weight: float = CORRIDOR_WEIGHT,
        pickup_weight: float = PICKUP_WEIGHT,
        bounded_horizon: bool = True,
        time_budget: float = TIME_BUDGET,
        max_rounds: int = MAX_ROUNDS,
    ):
        self._food_weight = food_weight
        self._food_decay = food_decay
        self._territory_weight = territory_weight
        self._space_weight = space_weight
        self._pessimism = pessimism
        self._corridor_weight = corridor_weight
        self._pickup_weight = pickup_weight
        # False prices the multiplier against the whole move budget, the
        # way it was priced before the match started ending at a margin.
        # Kept as the control for that measurement -- see
        # docs/algoritmo.md and `training.closer`.
        self._bounded_horizon = bounded_horizon
        self._time_budget = time_budget
        self._max_rounds = max_rounds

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
        moves = context.survivable_moves
        started = time.monotonic()
        best = max(moves, key=lambda d: self._value(position, d, 0))
        for rounds in range(1, self._max_rounds + 1):
            elapsed = time.monotonic() - started
            if elapsed * ROUND_COST > self._time_budget:
                break
            best = max(moves, key=lambda d: self._value(position, d, rounds))
        return best

    def _value(self, position: Position, direction: Direction, rounds: int = 0) -> float:
        """What `direction` is worth. Only ever called for a direction in
        `SafetyContext.safe_moves`, so the move itself can't be the fatal
        one -- `Position.blocked` is the same set `safe_moves` filtered on."""
        gained, after = self._advanced(position, direction)
        if position.theirs is None:
            return gained + self._evaluate(after)
        return gained + self._reply_value(after, rounds)

    def _advanced(self, position: Position, direction: Direction) -> tuple[float, Position]:
        """Our move: what it scores, and the position it leaves.

        Scoring is `game.sequence`'s, so taking the wanted digit pays
        `digit * 100 * multiplier` and taking any other costs a flat 500.
        Only the right one moves the cycle on; the wrong one leaves the
        window exactly where it was. Either way the piece leaves *that
        cell*, which is all the board below models.

        A multiplier pickup is the third thing a step can land on. It pays
        its flat 50 here; what it is really worth -- a step of multiplier
        on every digit still to come -- is priced at the leaf by
        `_pickup_value`, because it is a claim on the rest of the match
        rather than points banked now. It does not grow the snake, which
        `_stepped` already gets right: a pickup is not food, so nothing is
        swallowed and the tail advances as on any ordinary move.

        The `#` is the fourth, and the only one where the snake does not
        end up somewhere new: the move costs 500 and is otherwise thrown
        away. It is still worth generating, because it is the one legal
        move on a board where every other direction is a body or an edge
        -- 500 points against the 1500 and the forfeited match a death
        costs. The wall shrinks either way, so the position it leaves is
        the one with a round taken off the wall.
        """
        if step(position.mine.head, direction) in position.walls:
            return float(WALL_PENALTY), position.replacing(walls=shrunk(position.walls))
        mine, eaten = _stepped(position.mine, direction, position.digits)
        if mine.head in position.pickups:
            return float(MULTIPLIER_POINTS), position.replacing(
                mine=mine,
                pickups=position.pickups - {mine.head},
                multiplier=after_pickup(position.multiplier),
            )
        if eaten is None:
            return 0.0, position.replacing(mine=mine)
        return float(score_for(eaten, position.wanted, position.multiplier)), position.replacing(
            mine=mine,
            food=position.without(mine.head),
            wanted=after_eating(eaten, position.wanted),
        )

    def _reply_value(self, position: Position, rounds: int = 0) -> float:
        """What the position is worth once the opponent has answered."""
        outcomes = [self._after_reply(position, d, rounds) for d in _their_replies(position)]
        outcomes = [value for value in outcomes if value is not None]
        if not outcomes:
            return KILL_SCORE  # every reply available to them is fatal
        worst = min(outcomes)
        typical = sum(outcomes) / len(outcomes)
        return self._pessimism * worst + (1 - self._pessimism) * typical

    def _after_reply(
        self, position: Position, direction: Direction, rounds: int = 0
    ) -> float | None:
        """`None` for a reply that kills the opponent -- they won't play it.

        Their bite is charged against us at what it pays *them*: the
        cycle is shared, so the digit they take is the one we wanted,
        and the window slides on for both of us. Without this the search
        is indifferent to the opponent scoring -- when they take the
        piece we were racing for, our plan simply moves on to the next
        digit and the position reads as fine, though they have just
        banked the points.
        """
        if step(position.theirs.head, direction) in position.walls:
            # They butt the wall: they stay put, 500 poorer, and it is our
            # move again. Their loss counts for us exactly as their gains
            # count against us.
            bounced = position.replacing(walls=shrunk(position.walls))
            return self._our_best(bounced, rounds) - float(WALL_PENALTY)
        theirs, eaten = _stepped(position.theirs, direction, position.digits)
        blocked = frozenset(position.mine) | frozenset(theirs.cells[1:])
        if _dies(position.board, theirs.head, blocked):
            return None
        if theirs.head in position.pickups:
            took = position.replacing(
                theirs=theirs,
                pickups=position.pickups - {theirs.head},
                their_multiplier=after_pickup(position.their_multiplier),
            )
            return self._our_best(took, rounds) - float(MULTIPLIER_POINTS)
        if eaten is None:
            return self._our_best(position.replacing(theirs=theirs), rounds)
        answered = position.replacing(
            theirs=theirs,
            food=position.without(theirs.head),
            wanted=after_eating(eaten, position.wanted),
        )
        return self._our_best(answered, rounds) - float(
            score_for(eaten, position.wanted, position.their_multiplier)
        )

    def _our_best(self, position: Position, rounds: int = 0) -> float:
        """The third ply: the best we can do once they have answered.

        No legal follow-up at all means the reply killed us, which is the
        whole point of looking this far -- score it as the death it is
        rather than as the position we were standing in.
        """
        values = [gained + self._deeper(nxt, rounds) for gained, nxt in self._follow_ups(position)]
        return max(values) if values else _death_score(position)

    def _deeper(self, position: Position, rounds: int) -> float:
        """Judge the position, or spend another round looking at it: their
        reply to our follow-up, and our answer to that."""
        if rounds <= 0 or position.theirs is None:
            return self._evaluate(position)
        return self._reply_value(position, rounds - 1)

    def _follow_ups(self, position: Position):
        """Every position our own next move could reach from here, paired
        with what that move scores on the way."""
        board, blocked = position.board, position.blocked
        for direction in Direction:
            if _dies(board, step(position.mine.head, direction), blocked):
                continue
            yield self._advanced(position, direction)

    def _evaluate(self, position: Position) -> float:
        """The position's worth, with the four digits we may not eat as
        cells we can land on but not pass through: we never step on one
        while any other move lives, so a pocket whose only way out is
        across a digit is a pocket. Room that opens up only once we pay
        the fine is scored as the fine, not as room -- see `_fenced`.

        The logged death this prices: parked in a corner beside a 4 that
        wasn't edible yet, the opponent closed the one free cell, and the
        only move left was the 4 -- a 500-point bite into a dead end. The
        flood fill had counted the 4 as an exit the whole way in.

        The digits stay *reachable* all the same -- they are the targets
        the race in `game.chain` is run for. Walling them off outright was
        tried first and quietly cut the race down to its first digit,
        which cost fifteen points of win rate against the frozen bot.
        """
        exits = _exits(position)
        if exits.doomed:
            return _death_score(position)
        held = _reach(position, fenced=True, contested=True)
        if _room(held, position.fines) < len(position.mine):
            return self._fenced(position)
        reach = _reach(position, fenced=True)
        return self._terms(position, reach, fenced=True) - self._corridor_weight * exits.cornered

    def _fenced(self, position: Position) -> float:
        """Too little room once the digits we may not eat are impassable
        and the cells beside the opponent's head are theirs. If a wrong
        bite would open enough room, that is what it costs; if not, this
        is the death `_doomed` says it is."""
        held = _reach(position, fenced=False, contested=True)
        if len(held) < len(position.mine):
            return _doomed(position, len(held), len(position.mine))
        return WRONG_DIGIT + self._terms(position, _reach(position, fenced=False), fenced=False)

    def _terms(self, position: Position, reach: dict[Cell, int], fenced: bool) -> float:
        """The four terms, all in points.

        Territory and space are multiplied along with the food, because
        that is what they are proxies *for*: territory is worth points
        only in that a snake's share of the board is its share of the
        digits to come (see `_territory`), and those digits are worth our
        multiplier times their face value. Left unscaled they quietly
        switched themselves off when v4 arrived -- measured on the logged
        boards, territory was contributing 47 points and space 94 against
        a food term of 2493, where before the multiplier the same three
        stood at 47, 94 and 250. The ratio is the thing, and scaling
        restores the one that was tuned.
        """
        theirs = _their_reach(position, fenced)
        fines = position.fines if fenced else frozenset()
        cells = max(position.board.height * position.board.width, 1)
        ahead = position.multiplier
        return (
            self._food_weight * _food_value(position, reach, theirs, self._food_decay)
            + self._pickup_weight
            * _multiplier_value(position, reach, theirs, self._food_decay, self._bounded_horizon)
            + self._territory_weight * _territory(reach, theirs) / cells * ahead
            + self._space_weight * _room(reach, fines) / cells * ahead
        )


@dataclass(frozen=True)
class _Exits:
    """Where our head can go next from a leaf position, and how many of
    those cells the opponent -- who moves next -- cannot take first."""

    total: int
    uncontested: int

    @property
    def doomed(self) -> bool:
        """One way out, and they can step into it before we do."""
        return self.total == 1 and self.uncontested == 0

    @property
    def cornered(self) -> bool:
        """At most one exit they can't take, and at least one they can: a
        corridor they are in a position to herd us along, whatever the
        flood fill says about the room beyond it. A single exit with the
        opponent nowhere near it -- a gap between our own body and the
        wall -- is not that, and charging for it sent the bot up an edge
        and straight into a real shadow (arena seed 1024)."""
        return self.uncontested <= 1 and self.total > self.uncontested


def _exits(position: Position) -> _Exits:
    """The leaf is judged with the opponent to move, so a cell beside their
    head is theirs for the asking. Two of the three arena deaths in the
    first 40 games of the race-model bot were the same shape: running
    along an edge with the opponent one row inside, head level with ours,
    every move forced for ten turns until the wall. Flood fill and
    territory both read the position as fine the whole way, because the
    room *was* there -- it was the exit that wasn't.
    """
    exits = _free_neighbours(position, position.mine.head)
    if position.theirs is None:
        return _Exits(len(exits), len(exits))
    contested = set(_neighbours(position.theirs.head))
    return _Exits(len(exits), len(exits - contested))


def _free_neighbours(position: Position, cell: Cell) -> frozenset[Cell]:
    board, blocked = position.board, position.blocked
    return frozenset(
        neighbour for neighbour in _neighbours(cell)
        if board.in_bounds(*neighbour) and neighbour not in blocked
    )


def _neighbours(cell: Cell) -> tuple[Cell, ...]:
    return tuple(step(cell, direction) for direction in Direction)


def _their_replies(position: Position) -> list[Direction]:
    """The replies the opponent might actually play: the ones that don't
    kill them and, among those, the ones that don't swallow a digit they
    aren't allowed to -- unless every living reply does, in which case
    they take the fine over the wall, as `SafetyContext.safe_moves` has
    us do.

    Averaging over all four used to count a wrong bite as a reply they
    might make, and since it is scored at what it pays them it read as
    +500 for us: every position with a stray digit beside their head was
    inflated by a move no bot in the logs has ever played.
    """
    alive = [d for d in Direction if not _reply_dies(position, d)]
    return _without_fines(position, alive) or alive


def _without_fines(position: Position, directions: list[Direction]) -> list[Direction]:
    """The replies that cost them nothing: no wrong digit and no `#`.
    Both are 500-point mistakes we should not assume they make."""
    digits = position.digits
    return [
        d for d in directions
        if digits.get(step(position.theirs.head, d)) in (None, position.wanted)
        and step(position.theirs.head, d) not in position.walls
    ]


def _reply_dies(position: Position, direction: Direction) -> bool:
    if step(position.theirs.head, direction) in position.walls:
        return False  # they bounce off it 500 points poorer, not dead
    theirs, _ = _stepped(position.theirs, direction, position.digits)
    blocked = frozenset(position.mine) | frozenset(theirs.cells[1:])
    return _dies(position.board, theirs.head, blocked)


def _reach(position: Position, fenced: bool, contested: bool = False) -> dict[Cell, int]:
    """BFS distances from our head. `fenced` makes the digits we may not
    eat reachable but impassable; otherwise they are ordinary cells.

    `contested` also walls off the cells beside the opponent's head. The
    leaf is judged with them to move, so whichever of those they want is
    theirs -- the rule `SafetyContext.uncontested_moves` already applies
    at the root, and the room it measures is the room we actually keep.
    An arena death (seed 1020) was a pocket the plain flood fill read as
    138 cells of board, because its one mouth was the cell their head was
    about to step into.
    """
    terminal = position.fines if fenced else frozenset()
    blocked = position.blocked
    if contested and position.theirs is not None:
        blocked = blocked | frozenset(_neighbours(position.theirs.head))
    return position.board.distances_from(position.mine.head, blocked, terminal)


def _their_reach(position: Position, fenced: bool) -> dict[Cell, int] | None:
    """The same from the opponent's head, or None once they are gone.
    Computed once per leaf and shared by the food and territory terms."""
    if position.theirs is None:
        return None
    terminal = position.fines if fenced else frozenset()
    return position.board.distances_from(position.theirs.head, position.blocked, terminal)


def _room(reach: dict[Cell, int], fines: frozenset[Cell]) -> int:
    """Cells we can actually occupy: everything reached, less the digits
    we would only ever land on under duress."""
    return len(reach) - sum(1 for cell in fines if cell in reach)


def _dies(board: Board, head: Cell, blocked: frozenset[Cell]) -> bool:
    return not board.in_bounds(*head) or head in blocked


def _death_score(position: Position) -> float:
    """What dying here actually costs: the 1500-point swing, plus every
    bite we had left to take, at our own multiplier.

    The second half is the one that matters under v4 and the one the flat
    constant was missing -- see the note on `DEATH_SCORE`. It shrinks to
    nothing as the game runs out, which is right: a death on the last
    move really does cost only the swing.
    """
    return DEATH_SCORE - _remaining_food(position, 0) * position.multiplier


def _doomed(position: Position, space: int, length: int) -> float:
    """A pocket with fewer free cells than our body has cells is one we
    cannot fit back out of, however we coil: score it as the death it is,
    scaled by how close to fitting it was so that a nearly-big-enough
    pocket still beats walking straight into a wall."""
    return _death_score(position) * (1 - space / length)


def _food_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
) -> float:
    """What the board's food is worth from here: the bites we are
    predicted to win in the race for the window, each discounted by how
    many turns off it is (`game.chain`).

    It is a value of *our* bites only, never a net of theirs. Netting the
    opponent's run off ours was tried and stopped the bot eating: taking
    a digit slides the window for both sides, so the term after the bite
    measures a different race -- the one for the next digit -- and when
    the opponent happened to be better placed for that one, our own
    scoring read as a loss. On the logged board at turn 288 of 847159a8
    stepping onto the 1 was worth +100 and swung the term from +77 to
    -130, so the bot stepped away, and kept stepping away for 150 turns.
    The race model never flips sign that way: it only ever adds what we
    take, and a digit they will beat us to simply isn't added.
    """
    if not position.food:
        return 0.0
    return _run_value(position, reach, theirs, decay) * position.multiplier


def _run_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
) -> float:
    chain = best_chain(
        position.digits, position.wanted, reach, decay,
        their_reach=theirs, their_delay=position.their_delay, horizon=position.moves_left,
    )
    return chain.value if chain else 0.0


def _multiplier_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
    bounded: bool = True,
) -> float:
    """What the multiplier is worth here: the steps we already hold over
    the opponent, plus the best pickup still on the board.

    It is *not* discounted by how much of the board we are winning, and
    that was measured, not assumed. The reasoning for discounting it was
    good -- a multiplier multiplies food, so if the opponent is taking
    every digit another step of it multiplies nothing, and the logs had
    the bot reaching x7 with nothing to multiply. Scaling both halves by
    our share of the ground (0.15 to 0.24 on those boards) cut the term
    by about eighty percent exactly there.

    It lost. Against a digit-racing opponent, 600 games a side over six
    seeds: 61.7% against 65.6%, and a paired margin of **-2404 points a
    game** with t = -3.29, worse on six seeds out of six. Our pickups fell
    from 9.4 a game to 5.7, and those four pickups were worth more than
    the wasted walking. The lesson is that a bad race position now says
    little about the whole match -- the cycle is shared and the board
    turns over, so being shut out at this instant is not being shut out
    for the twenty bites still to come. The multiplier is worth having
    even while losing.
    """
    return _held_multiplier(position, bounded) + _pickup_value(
        position, reach, theirs, decay, bounded
    )


def _held_multiplier(position: Position, bounded: bool = True) -> float:
    """The steps we hold, less the steps they hold, each worth every digit
    there is still time to eat.

    Being on every leaf is the point. It is the same number for every move
    that doesn't take a pickup, so it changes no ordinary decision -- but
    the move that *does* take one raises it by a step's worth, which is
    what stops the approach term below being a promise the bot can collect
    forever without ever cashing it.

    Their steps are subtracted because the multiplier, unlike the digit
    cycle, is not shared: a pickup they take is worth the same to them as
    it would have been to us, and nothing about our own scoring flips sign
    when they take one -- which is what made netting their *food* run a
    disaster (see `_food_value`).
    """
    return _worth_of(position, position.multiplier, 0, bounded)


def _worth_of(position: Position, multiplier: int, steps: int, bounded: bool) -> float:
    """What holding `multiplier` against theirs is worth, `steps` from now.

    Split out from `_held_multiplier` because the pickup term needs the
    same number one step higher up, and the *difference* between the two
    is what a pickup actually pays (see `_step_worth`).
    """
    held = multiplier - position.their_multiplier
    return held * _food_still_to_multiply(position, multiplier, steps, bounded)


def _step_worth(position: Position, steps: int, bounded: bool) -> float:
    """What one more step of multiplier adds, taken `steps` from now.

    Not the same thing as one step's worth of bites, and the difference is
    the whole of this change. When the match ran to `remaining_moves == 0`
    the multiplier was linear in exactly the way the note on
    `TURNS_PER_BITE` describes: x2 to x3 added one more copy of every
    future bite, the same as x1 to x2, and how high the multiplier already
    stood did not enter into it.

    It ends at a 1500-point margin instead (`game.closeout`), and that
    makes the steps diminish, because a bigger multiplier reaches the
    margin sooner and so has fewer bites left to multiply. Asking for the
    difference rather than for a step's face value is what keeps the
    "taking beats waiting" invariant true by construction: taking the
    pickup now pays exactly this, undiscounted, so the discounted promise
    of standing beside it is always smaller.
    """
    stepped = after_pickup(position.multiplier)
    return _worth_of(position, stepped, steps, bounded) - _worth_of(
        position, position.multiplier, steps, bounded
    )


def _pickup_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
    bounded: bool = True,
) -> float:
    """The best pickup still going to be there when we arrive, discounted
    by how far off it is.

    The opponent gets **one** of them, not all of them. That is the whole
    subtlety, and getting it wrong cost three logged matches: the first
    version scored every pickup the opponent was nearer to at zero, so
    whenever they stood nearer to both -- 31% of all logged turns -- the
    term was flat zero and nothing on the board pulled the bot toward a
    pickup at all. It spent those turns on territory instead, drifted
    further from the next pickup, and arrived second again. Against the
    one opponent that farms pickups, that compounded into 8 pickups to
    their 13 on equal bites, and three straight losses on multiplier.

    So exactly one cell is written off: the one they reach first *and*
    soonest. The other is still worth walking to, because the move that
    takes theirs is the move that leaves ours alone.
    """
    ours = [(cell, reach[cell]) for cell in position.pickups if cell in reach]
    claimed = _claimed_by_them(ours, theirs)
    return max(
        (
            _one_pickup(position, steps, decay, bounded)
            for cell, steps in ours
            if cell != claimed
        ),
        default=0.0,
    )


def _claimed_by_them(ours: list[tuple[Cell, int]], theirs: dict[Cell, int] | None) -> Cell | None:
    """The single pickup we should write off: of the ones the opponent
    beats us to, the one they get to soonest. None if we are first to
    every one of them, and never more than one whatever the board looks
    like -- a snake can only be in one place."""
    if theirs is None:
        return None
    losing = [
        (theirs.get(cell, _UNREACHABLE), cell)
        for cell, steps in ours
        if theirs.get(cell, _UNREACHABLE) < steps
    ]
    return min(losing)[1] if losing else None


def _one_pickup(position: Position, steps: int, decay: float, bounded: bool = True) -> float:
    return (MULTIPLIER_POINTS + _step_worth(position, steps, bounded)) * decay ** steps


def _food_still_to_multiply(
    position: Position, multiplier: int, steps: int, bounded: bool
) -> float:
    """What a step of multiplier gets to multiply: the bites left before
    the match is decided, at the average face value of one.

    `_remaining_food` answers the same question against the move budget,
    and that was the right horizon while the match ran to
    `remaining_moves == 0`. It doesn't. The match ends the moment either
    side leads by more than `DEATH_SWING` (`game.closeout`), which at the
    rate either side scores is a long way short of 150 moves -- across the
    thirteen matches logged on 26 Sep it was 60 of our moves, and 32 bites
    to their side against 6 to ours.

    That mattered because the old horizon made a pickup worth about nine
    times a bite at x1 and three times at x3, and the bot bought
    multiplier it never got to spend: one logged match reached x15 with
    **zero** points from food. `moves_left` was promising 6.5 more bites
    where the margin allowed two.

    Bounded by both sides, because either can end it, and by
    `moves_left`, which is still a ceiling.
    """
    if position.moves_left is None:
        return 0.0
    horizon = position.moves_left if not bounded else _moves_until_decided(position, multiplier)
    return max(0, horizon - steps) / TURNS_PER_BITE * AVERAGE_BITE_POINTS


def _moves_until_decided(position: Position, multiplier: int) -> float:
    """How many of our own moves the match has left before someone's lead
    passes `DEATH_SWING` and ends it.

    Both sides' scoring rates are the one in the note on
    `TURNS_PER_BITE` -- a bite of `AVERAGE_BITE_POINTS` every
    `TURNS_PER_BITE` moves -- times their multiplier. That rate is what
    the bot *should* manage rather than what it currently does (once every
    131 moves in the Sep 26 logs); using the broken rate would price the
    term to keep it broken.
    """
    ours = _moves_to_swing(DEATH_SWING + 1 - position.lead, multiplier)
    theirs = _moves_to_swing(DEATH_SWING + 1 + position.lead, position.their_multiplier)
    return min(position.moves_left, ours, theirs)


def _moves_to_swing(points_needed: float, multiplier: int) -> float:
    """How long a side needs to score `points_needed`. Zero when they are
    already there: the match is over and nothing further gets multiplied."""
    if points_needed <= 0:
        return 0.0
    return points_needed * TURNS_PER_BITE / (AVERAGE_BITE_POINTS * multiplier)


def _remaining_food(position: Position, steps: int) -> float:
    """Every digit there is still time to eat after `steps` moves, at the
    average face value of a bite.

    What is left of the *match*, over the move budget -- which is what
    `_death_score` wants, and the only caller left. Dying forfeits the
    whole match, and that does not get cheaper because the match is going
    to end at a margin rather than run the budget out. The multiplier
    terms want the other question and ask
    `_food_still_to_multiply` instead.
    """
    if position.moves_left is None:
        return 0.0
    left = max(0, position.moves_left - steps)
    return left / TURNS_PER_BITE * AVERAGE_BITE_POINTS


def _territory(reach: dict[Cell, int], theirs: dict[Cell, int] | None) -> int:
    """Cells we'd get to strictly sooner than the opponent would.

    Food spawns uniformly at random and is replaced the moment it's
    eaten, so over a whole game a snake's share of the food is roughly
    its share of the board by this measure -- which is why it's worth
    points here and not just a tiebreak.
    """
    if theirs is None:
        return len(reach)
    return sum(1 for cell, steps in reach.items() if steps < theirs.get(cell, _UNREACHABLE))

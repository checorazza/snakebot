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
from game.bombs import blast_cost, blast_zone, triggered
from game.crash import KEPT_CELLS, TAIL_FOOD_POINTS, crash_cost, tail_food_value
from game.shooting import SHOT_FOOD_POINTS
from game.star import (
    STAR_POINTS,
    STAR_TURNS,
    after_eating as star_restart,
    is_invincible,
)
from game.board import Board
from game.direction import Direction, step
from game.safety import SafetyContext
from game.walls import shrunk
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

# Points, to match the server's own scale. What a bite is worth is
# `game.sequence`'s business, not a constant here: it runs from +900 for
# a wanted 9 down to -500 for anything unwanted.
#
# What crashing costs is `game.crash`'s business, and since v7 it is not
# a constant at all. It used to be: a death ended the match and swung the
# margin 1500, so `DEATH_SCORE` was that swing and `_death_score` added
# the bites the match had left, because forfeiting the rest of the game
# was the part the flat number missed.
#
# None of that survives. A crash ends nothing, pays the opponent nothing,
# and costs two things that both depend on the position: our score, whole
# if we have not crashed yet and 500 if we have, and our tail, which
# becomes food for them at 100 a cell times *their* multiplier. Three
# cells long with nothing banked it is nearly free; long and ahead it is
# the match. So the number is computed per position and there is no
# constant left to tune.
#
# `CRASH_FLOOR` is what remains: the worst a single crash can be made to
# look to a caller with no position to hand, kept because a few places
# still want a sentinel that is unambiguously terrible.
CRASH_FLOOR = -1500.0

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
# What a turn of star invincibility is worth, as a fraction of what a
# crash would cost us right now (`game.crash`).
#
# Fifty turns in which nothing on the board can take a point: no crash
# penalty, no score wipe, no tail shed, no fine for a wrong digit, and
# bombs that go off without charging us (`game.star`). What that is
# worth is what it saves, and what it saves is the crash we would
# otherwise have had -- the logged rate is about one a side per two
# hundred moves, which is where the denominator comes from.
#
# Priced this way a star is worth having and not worth crossing a board
# for: at a score of 20,000 a turn of cover saves about 100 points and
# the fifty of them about 5,000, against the 100 x multiplier the star
# pays on the way in. `STAR_WEIGHT` scales the estimate, and the term
# has the same two halves as the multiplier for the same reason -- an
# approach term with nothing crediting the prize once taken is a promise
# the bot collects forever without ever cashing it (see `TURNS_PER_BITE`).
CRASHES_PER_MATCH = 200.0
STAR_WEIGHT = 1.0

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

# Measurement switch: with this on, `best_move` plays the base search and
# stops, without ever reading the clock.
#
# It exists because the clock makes the bot **non-deterministic**, and
# that quietly poisoned every measurement taken against it. How deep a
# turn gets depends on how long the previous passes happened to take,
# which depends on what else the machine was doing -- so the same seed,
# the same code and the same opponent play a different game each run.
# Measured directly: three runs of arena seed 1001 scored A 37124, 32879
# and 61023, winning the third. A "seed" was never a fixed game at all.
#
# Turning it on costs little and is honest about what it costs: across
# 174 real v8 turns the search reached the base depth on 150 of them
# anyway, and the one A/B of a bigger budget came back a flat 48.3% over
# 120 games. So this is close to what the bot does in earnest, and unlike
# the bot in earnest it does the same thing twice.
#
# `training.arena --fixed-depth` sets it. Live play leaves it off.
FIXED_DEPTH = False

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
    # Shed tails (v7): `tail_food` is theirs for us to eat, `shed` is ours
    # for them. Not in `blocked` -- both are walkable by both snakes.
    tail_food: frozenset[Cell] = frozenset()
    shed: frozenset[Cell] = frozenset()
    # Shot food (v9): `*` either snake may eat. Unlike the shed tail
    # there is no side to it, so it is a race and not a gift.
    shot_food: frozenset[Cell] = frozenset()
    # Stars, and the turns of invincibility each side has left (v10).
    stars: frozenset[Cell] = frozenset()
    invincible: int = 0
    their_invincible: int = 0
    # Proximity bombs (v8) as (cell, marker) pairs -- the marker is what
    # says how far each reaches -- and the cells their reach covers,
    # carried alongside rather than recomputed because every leaf asks.
    # Both empty once the bombs expire (`game.bombs.still_armed`).
    bombs: tuple[tuple[Cell, str], ...] = ()
    blast: frozenset[Cell] = frozenset()
    wanted: int = FIRST_WANTED  # shared: one cycle, both snakes
    multiplier: int = FIRST_MULTIPLIER  # ours; every digit we eat pays this many times
    their_multiplier: int = FIRST_MULTIPLIER
    their_delay: int = 0  # turns the opponent is expected to keep stalling (`game.hesitation`)
    moves_left: int | None = None  # our moves left in the game; None for no horizon
    # The scoreboard, as the turn started. Deliberately *not* updated ply
    # by ply even though the search knows what every move pays: these are
    # facts about the match, and holding them still is what keeps
    # `_held_multiplier` the same number on every leaf -- the property
    # that stops the pickup term being a promise the bot can collect
    # forever (see `TURNS_PER_BITE` above).
    #
    # They are here because `_crash_score` cannot be a constant: what a
    # crash costs is our score if it is our first and 500 if it is not.
    my_score: int = 0
    their_score: int = 0
    crashed: int = 0  # our crashes so far; the first one is the expensive one
    their_crashed: int = 0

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

    def without(self, cell: Cell, digit: int | None = None) -> tuple[tuple[Cell, int], ...]:
        """The food left once whatever is on `cell` has been eaten.

        Taking the digit the board is serving clears **every copy of it**,
        not just the one bitten -- that is v6 (30 Sep 2026), which put
        each window digit on the board three to five times so that no one
        could sit on the only copy. A wrong digit still only consumes the
        copy touched, and the server puts another of the same value back.
        """
        gone = self._cleared_by(cell, digit)
        return tuple(entry for entry in self.food if entry[0] not in gone)

    def _cleared_by(self, cell: Cell, digit: int | None) -> frozenset[Cell]:
        """Which food cells a bite on `cell` takes off the board."""
        if digit != self.wanted:  # None is never a digit, so this is safe
            return frozenset({cell})
        return frozenset(pos for pos, value in self.food if value == digit)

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
            tail_food=context.tail_food,
            shed=context.shed,
            shot_food=context.shot_food,
            stars=context.stars,
            invincible=context.invincible,
            their_invincible=context.their_invincible,
            bombs=tuple(sorted(context.board.bombs().items())) if context.blast else (),
            blast=context.blast,
            wanted=context.wanted if wanted is None else wanted,
            multiplier=context.multiplier,
            their_multiplier=context.their_multiplier,
            their_delay=context.their_delay,
            moves_left=context.moves_left,
            my_score=context.my_score,
            their_score=context.their_score,
            crashed=context.crashed,
            their_crashed=context.their_crashed,
        )

    @property
    def lead(self) -> int:
        """Our score minus theirs."""
        return self.my_score - self.their_score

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
        star_weight: float = STAR_WEIGHT,
        race_softness: float | None = None,
        early_credit: float | None = None,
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
        self._star_weight = star_weight
        # How sharply the race for the first digit reads (`game.chain`).
        # None takes the module's own value; the knob is here so it can
        # be A/B'd against it.
        self._race_softness = race_softness
        # See `game.chain.EARLY_ARRIVAL_CREDIT`: how much of the wait
        # beside a not-yet-edible digit counts. Off by default.
        self._early_credit = early_credit
        self._time_budget = time_budget
        self._max_rounds = max_rounds

    def best_move(self, context: SafetyContext, wanted: int = FIRST_WANTED) -> Direction:
        """The highest-scoring move. Callers handle the case where nothing
        survives -- by then every move is equally lost.

        Ranged over the moves that neither crash nor walk into a bomb,
        and the two exclusions are there for opposite reasons.

        A **wrong digit is deliberately still in**, which is why this is
        not simply `safe_moves`: that strikes wrong bites off because the
        tactics which cannot reason about food would otherwise walk onto
        one for a cell of room. This can reason about them -- `_advanced`
        prices a wrong bite at its real -500 -- and paying that 500 to
        step the cycle onto a digit the board actually holds is the whole
        of `game.chain`. It is a trade worth being able to make.

        A **blast zone is not**, and leaving it to the price was a real
        mistake rather than a tuning one. Of the seven zones walked into
        across the six v8 matches logged on 14-16 Oct, every one came
        from this search, every one had a clean move available, and the
        margin it won by was 0, 0, 4, 7, 26, 242 and 3464 points. The
        reason it was so close is that an explosion costs our *score*,
        and by then our score was 16, 7, 2, 191, 4 and 236 -- wiped by
        the previous bomb, which made the next one cost the 500 floor and
        nothing more. Each blast bought the next one cheap.

        It should never have been a trade. Nothing edible is ever inside
        a zone (`game.bombs`), so entering buys nothing that waiting a
        turn would not; a rule that says "never while there is an
        alternative" loses nothing and cannot spiral. The fallback is
        still there for a head with nowhere clean to go.
        """
        position = Position.from_context(context, wanted)
        moves = _worth_searching(context)
        started = time.monotonic()
        best = max(moves, key=lambda d: self._value(position, d, 0))
        if FIXED_DEPTH:
            return best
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
        window exactly where it was. The right one also clears every
        other copy of itself -- see `Position.without`.

        A multiplier pickup is the second thing a step can land on. It
        pays its flat 50 here; what it is really worth -- a step of
        multiplier on every digit still to come -- is priced at the leaf
        by `_pickup_value`, because it is a claim on the rest of the
        match rather than points banked now. It does not grow the snake.

        Shed tail is the third and fourth, and they are the same cells
        seen from opposite sides (`game.crash`). The ones carrying *our*
        letter are theirs, dropped when they crashed: +100 times our
        multiplier and a cell of growth, in any order, with no sequence
        to respect and no replacement once taken. The ones carrying
        theirs are what *we* dropped, and stepping on one only wipes it
        off the board -- no points, no growth. That is not a wasted move
        though: it is the only way to stop them collecting it.

        The `#` is no longer a case here at all. Walking at one is a
        crash now rather than a flat fine, and crashes are not generated
        as moves -- `best_move` and `_follow_ups` both range over the
        moves that do not crash.
        """
        gained, after = self._stepped_onto(position, direction)
        return _with_any_blast(position, after, gained)

    def _stepped_onto(self, position: Position, direction: Direction) -> tuple[float, Position]:
        """The move itself, before any bomb is accounted for."""
        mine, eaten = _stepped(position.mine, direction, position.digits)
        head = mine.head
        scraps = self._our_scrap_step(position, head)
        if scraps is not None:
            return scraps
        if head in position.pickups:
            return float(MULTIPLIER_POINTS), position.replacing(
                mine=mine,
                pickups=position.pickups - {head},
                multiplier=after_pickup(position.multiplier),
            )
        if eaten is None:
            return 0.0, position.replacing(mine=mine)
        return float(score_for(eaten, position.wanted, position.multiplier)), position.replacing(
            mine=mine,
            food=position.without(head, eaten),
            wanted=after_eating(eaten, position.wanted),
        )

    def _reply_value(self, position: Position, rounds: int = 0) -> float:
        """What the position is worth once the opponent has answered."""
        outcomes = [self._after_reply(position, d, rounds) for d in _their_replies(position)]
        outcomes = [value for value in outcomes if value is not None]
        if not outcomes:
            # Every reply they have crashes. Not a kill any more: they
            # pay for it and play on, and we get the tail.
            return _their_crash_value(position)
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
        theirs, eaten = _stepped(position.theirs, direction, position.digits)
        blocked = frozenset(position.mine) | frozenset(theirs.cells[1:])
        if _crashes(position.board, theirs.head, blocked | position.walls):
            return None
        # A bomb under them is the mirror of one under us: their score
        # goes, which moves the margin our way, and the bomb is spent for
        # the rest of the search. Taken off the position once, before the
        # branches, so no deeper ply can charge the same bomb twice.
        credit, position = _their_blast(position, theirs.head)
        return credit + self._reply_outcome(position, theirs, eaten, rounds)

    def _reply_outcome(
        self, position: Position, theirs: Body, eaten: int | None, rounds: int
    ) -> float:
        """What their move leaves, once crashing and bombs are settled."""
        on_tail = self._their_tail_step(position, theirs, rounds)
        if on_tail is not None:
            return on_tail
        if theirs.head in position.pickups:
            took = position.replacing(
                theirs=theirs,
                pickups=position.pickups - {theirs.head},
                their_multiplier=after_pickup(position.their_multiplier),
            )
            return self._next_round(took, rounds) - float(MULTIPLIER_POINTS)
        if eaten is None:
            return self._next_round(position.replacing(theirs=theirs), rounds)
        answered = position.replacing(
            theirs=theirs,
            food=position.without(theirs.head, eaten),
            wanted=after_eating(eaten, position.wanted),
        )
        return self._next_round(answered, rounds) - float(
            score_for(eaten, position.wanted, position.their_multiplier)
        )

    def _next_round(self, position: Position, rounds: int = 0) -> float:
        """Hand over to our next move, a round having gone by.

        Both snakes have moved, which is exactly when the `#` loses a cell
        at each end (`game.walls`). The wall used to be shrunk only when
        somebody walked into one, which was never the rule and only
        happened to come up there; now that walking into one is a crash
        and crashes are not searched, this is the only place it happens --
        and the right one. A corridor a wall appears to seal may well be
        open by the time we could reach it.
        """
        return self._our_best(position.replacing(walls=shrunk(position.walls)), rounds)

    def _our_scrap_step(
        self, position: Position, head: Cell
    ) -> tuple[float, Position] | None:
        """Our move onto something a snake left behind, or None if the
        cell holds no such thing.

        Three kinds and they are told apart only by which set the cell
        is in. `*` is shot food, open to both of us (`game.shooting`).
        The circled letter that is ours is their shed tail, open to us
        alone. The other circled letter is what *we* shed: stepping on
        it only wipes it, which is how it is denied to them
        (`game.crash`).
        """
        if head in position.stars:
            # Feeds like any loose food, and buys fifty turns in which
            # nothing on this board can cost us a point (`game.star`).
            return float(STAR_POINTS * position.multiplier), position.replacing(
                mine=position.mine.stepped(head, ate=True),
                stars=position.stars - {head},
                invincible=star_restart(position.invincible),
            )
        if head in position.shot_food:
            return float(SHOT_FOOD_POINTS * position.multiplier), position.replacing(
                mine=position.mine.stepped(head, ate=True),
                shot_food=position.shot_food - {head},
            )
        if head in position.tail_food:
            return float(TAIL_FOOD_POINTS * position.multiplier), position.replacing(
                mine=position.mine.stepped(head, ate=True),
                tail_food=position.tail_food - {head},
            )
        if head in position.shed:
            mine, _ = _stepped(position.mine, _towards(position.mine.head, head), position.digits)
            return 0.0, position.replacing(mine=mine, shed=position.shed - {head})
        return None

    def _their_tail_step(
        self, position: Position, theirs: Body, rounds: int
    ) -> float | None:
        """Their move onto a shed tail, or None if it is not one.

        The two cells look identical on the board and mean opposite
        things. The ones we dropped are theirs to eat, at 100 times their
        multiplier, and they grow on them. The ones they dropped are no
        use to them at all: stepping on one only wipes it, which is how
        they deny it to us (`game.crash`).
        """
        head = theirs.head
        if head in position.shot_food:
            # Theirs to take as much as ours, and charged against us at
            # what it pays them -- the same accounting as their bite.
            taken = position.replacing(
                theirs=position.theirs.stepped(head, ate=True),
                shot_food=position.shot_food - {head},
            )
            return self._next_round(taken, rounds) - float(
                SHOT_FOOD_POINTS * position.their_multiplier
            )
        if head in position.shed:
            fed = position.replacing(
                theirs=position.theirs.stepped(head, ate=True),
                shed=position.shed - {head},
            )
            return self._next_round(fed, rounds) - float(
                TAIL_FOOD_POINTS * position.their_multiplier
            )
        if head in position.tail_food:
            wiped = position.replacing(
                theirs=theirs, tail_food=position.tail_food - {head}
            )
            return self._next_round(wiped, rounds)
        return None

    def _our_best(self, position: Position, rounds: int = 0) -> float:
        """The third ply: the best we can do once they have answered.

        No legal follow-up at all means the reply killed us, which is the
        whole point of looking this far -- score it as the death it is
        rather than as the position we were standing in.
        """
        values = [gained + self._deeper(nxt, rounds) for gained, nxt in self._follow_ups(position)]
        return max(values) if values else _crash_score(position)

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
            if _crashes(board, step(position.mine.head, direction), blocked):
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
            return _crash_score(position)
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
            self._food_weight
            * _food_value(
                position, reach, theirs, self._food_decay,
                self._race_softness, self._early_credit,
            )
            + self._pickup_weight * _multiplier_value(position, reach, theirs, self._food_decay)
            + self._star_weight * _star_value(position, reach, theirs, self._food_decay)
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
    alive = [d for d in Direction if not _reply_crashes(position, d)]
    return _without_fines(position, alive) or alive


def _without_fines(position: Position, directions: list[Direction]) -> list[Direction]:
    """The replies that cost them nothing: no wrong digit, and no step
    into a blast zone.

    Both are mistakes we should not assume they make, and the zone is
    the bigger of the two -- it is their whole score, and since nothing
    edible is ever in there they have no reason to pay it. Assuming they
    walk in reads as free points for us and plans around a gift.

    The `#` used to be listed here too and no longer needs to be:
    walking at one is a crash, and `_their_replies` has already dropped
    the crashes before this sees the list.
    """
    digits = position.digits
    heads = {d: step(position.theirs.head, d) for d in directions}
    return [
        d for d, head in heads.items()
        if digits.get(head) in (None, position.wanted) and head not in position.blast
    ]


def _reply_crashes(position: Position, direction: Direction) -> bool:
    theirs, _ = _stepped(position.theirs, direction, position.digits)
    blocked = frozenset(position.mine) | frozenset(theirs.cells[1:]) | position.walls
    return _crashes(position.board, theirs.head, blocked)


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
    # A blast zone is walkable and nothing worth eating is ever inside
    # one, so a route through it is never a route we would take -- and a
    # BFS that walks through anyway reports food as nearer than it is.
    # Walled off rather than made terminal: there is no reason to end a
    # move in there either.
    blocked = position.blocked | position.blast
    if contested and position.theirs is not None:
        blocked = blocked | frozenset(_neighbours(position.theirs.head))
    return position.board.distances_from(position.mine.head, blocked, terminal)


def _their_reach(position: Position, fenced: bool) -> dict[Cell, int] | None:
    """The same from the opponent's head, or None once they are gone.
    Computed once per leaf and shared by the food and territory terms.

    The blast zones are walled off here too. `_reach` walls them off for
    us, and charging a detour to one side only is worse than charging it
    to neither: every term that uses both -- the territory split, and
    the race in `game.chain` -- compares the two distances, so the gap
    would read as them being nearer to everything. They are bound by the
    same rule we are.

    Worth saying what this did *not* turn out to explain. The bot read
    as level-or-ahead in the race for the edible digit on 51% of the
    logged v8 turns with the asymmetry and 52% without it -- the detours
    almost never change which copy of a digit is nearest, because v6 put
    three to five of each on the board. So this is a consistency fix,
    not the reason we were nearer to the digit on only 44% of turns and
    to a pickup on 42%. That is still unexplained.
    """
    if position.theirs is None:
        return None
    terminal = position.fines if fenced else frozenset()
    return position.board.distances_from(
        position.theirs.head, position.blocked | position.blast, terminal
    )


def _room(reach: dict[Cell, int], fines: frozenset[Cell]) -> int:
    """Cells we can actually occupy: everything reached, less the digits
    we would only ever land on under duress."""
    return len(reach) - sum(1 for cell in fines if cell in reach)


def _their_blast(position: Position, head: Cell) -> tuple[float, Position]:
    """What their move into a blast zone is worth to us, and the position
    with those bombs spent.

    Their score coming off the board moves the margin exactly as ours
    going on it would, which is the same accounting `_after_reply`
    already applies to their bites.
    """
    if head not in position.blast:
        return 0.0, position
    gone = triggered(dict(position.bombs), head)
    left = tuple((cell, marker) for cell, marker in position.bombs if cell not in gone)
    return float(blast_cost(position.their_score)), position.replacing(
        bombs=left, blast=blast_zone(dict(left)), their_score=0
    )


def _with_any_blast(before: Position, after: Position, gained: float) -> tuple[float, Position]:
    """`after` and `gained`, with a bomb charged if the head ended its
    move inside one's reach.

    On top of the move rather than instead of it: v8 is explicit that an
    explosion does not stop the snake, does not shed its tail and is not
    a crash. Whatever the step was worth still counts, and the score goes
    to zero anyway (`game.bombs`).

    More than one bomb can be in reach, and that still costs one score,
    not two -- so the charge is taken once and every bomb that went off
    is cleared.
    """
    head = after.mine.head
    if head not in before.blast:
        return gained, after
    gone = triggered(dict(before.bombs), head)
    left = tuple((cell, marker) for cell, marker in before.bombs if cell not in gone)
    return gained - blast_cost(before.my_score), after.replacing(
        bombs=left, blast=blast_zone(dict(left)), my_score=0
    )


def _worth_searching(context: SafetyContext) -> list[Direction]:
    """The moves `best_move` ranks: no crashes, and no blast zone unless
    every remaining move is one."""
    standing = context.non_crashing_moves
    clear = [d for d in standing if step(context.me.head, d) not in context.blast]
    return clear or standing


def _towards(origin: Cell, cell: Cell) -> Direction:
    """The direction stepping from `origin` onto the cell beside it."""
    row, col = cell[0] - origin[0], cell[1] - origin[1]
    return next(d for d in Direction if step((0, 0), d) == (row, col))


def _crashes(board: Board, head: Cell, blocked: frozenset[Cell]) -> bool:
    """Whether putting a head on this cell is a crash: off the board, or
    onto a body or a `#`. `blocked` is expected to carry the walls, which
    `Position.blocked` does -- since v7 a wall bump is a crash like the
    rest and no longer its own case (`game.crash`)."""
    return not board.in_bounds(*head) or head in blocked


def _crash_score(position: Position) -> float:
    """What crashing here actually costs, as a negative number.

    Two halves, and neither is a constant (`game.crash`):

    * **The score.** The first crash of the match takes all of it; every
      one after takes 500. So the same crash is nearly free for a bot
      that has banked nothing and ruinous for one that is ahead -- which
      is the right shape, and the opposite of a flat penalty.
    * **The tail.** Everything past the third cell becomes food the
      opponent may eat, at `TAIL_FOOD_POINTS` a cell times *their*
      multiplier. A long snake crashing hands over a trail worth more
      than most digits.

    What is deliberately not in here is the rest of the match. The old
    `_death_score` charged it because a death really did forfeit every
    bite left, and that was most of the cost under v4. A crash forfeits
    one move and three cells of length. The game goes on.
    """
    if is_invincible(position.invincible):
        # A star makes a crash cost nothing but the turn: we stay where
        # we were, keep the tail, and the scoreboard does not move
        # (`game.star`). Still worth avoiding, still not worth fearing.
        return -_turn_worth(position)
    lost = crash_cost(position.my_score, first=position.crashed == 0)
    fed = tail_food_value(_shed_cells(position.mine), position.their_multiplier)
    return -float(lost + fed)


def _their_crash_value(position: Position) -> float:
    """The mirror: what it is worth to us that *they* have to crash.

    No +1000 any more -- they simply lose what `game.crash` says they
    lose, and we get their tail if we can walk it. Their score coming off
    the board moves the margin as surely as ours going on it.
    """
    if position.theirs is None:
        return 0.0
    if is_invincible(position.their_invincible):
        return 0.0  # a star means their crash costs them nothing either
    lost = crash_cost(position.their_score, first=position.their_crashed == 0)
    fed = tail_food_value(_shed_cells(position.theirs), position.multiplier)
    return float(lost + fed)


def _turn_worth(position: Position) -> float:
    """What one turn is worth at our current rate of scoring -- the only
    thing a crash costs an invincible snake."""
    return AVERAGE_BITE_POINTS * position.multiplier / TURNS_PER_BITE


def _shed_cells(body: Body | None) -> int:
    """How many cells a crash would turn into food, for a body this long."""
    return max(0, len(body) - KEPT_CELLS) if body is not None else 0


def _doomed(position: Position, space: int, length: int) -> float:
    """A pocket with fewer free cells than our body has cells.

    It used to be a deferred death: nowhere to coil meant the match ended
    a few moves later. Under v7 it is a deferred *crash*, and the crash
    is also the way out -- shedding back to three cells frees a snake
    that cannot fit anywhere else. So it costs what a crash costs and not
    what a game costs, still scaled by how close the pocket came to
    fitting, so a nearly-big-enough one beats walking straight at a wall.
    """
    return _crash_score(position) * (1 - space / length)


def _food_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
    softness: float | None = None,
    early_credit: float | None = None,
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
    return _run_value(
        position, reach, theirs, decay, softness, early_credit
    ) * position.multiplier


def _run_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
    softness: float | None = None,
    early_credit: float | None = None,
) -> float:
    chain = best_chain(
        position.digits, position.wanted, reach, decay,
        their_reach=theirs, their_delay=position.their_delay, horizon=position.moves_left,
        softness=softness, early_credit=early_credit,
    )
    return chain.value if chain else 0.0


def _star_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
) -> float:
    """What the stars are worth here: the cover we already hold, plus the
    nearest one we would reach first.

    Two halves, like the multiplier term and for the same reason. The
    held half is the same number on every leaf that does not take a
    star, so it changes no ordinary decision -- but the move that *does*
    take one raises it by the full fifty turns, which is what stops the
    approach half being a promise the bot can stand beside forever.

    One star is conceded, the one they reach sooner, on the same
    reasoning as a pickup: a snake can only be in one place. In the
    frenzy there are ten and conceding one costs nothing.
    """
    return _held_cover(position) + _nearest_star(position, reach, theirs, decay)


def _held_cover(position: Position) -> float:
    """What the turns of cover we are holding are worth, less theirs.

    Theirs is subtracted because an invincible rival is not merely safe:
    running into us cuts our tail for free, over and over, for as long
    as it lasts (`game.star`). Their cover is our problem as much as
    ours is theirs.
    """
    return _cover_value(position, position.invincible) - _cover_value(
        position, position.their_invincible
    )


def _cover_value(position: Position, turns: int) -> float:
    """What `turns` of immunity saves, at what a crash costs right now."""
    exposure = crash_cost(position.my_score, first=position.crashed == 0)
    return turns * exposure / CRASHES_PER_MATCH


def _nearest_star(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
) -> float:
    """The best star still going to be there when we arrive, discounted
    by how far off it is."""
    ours = [(cell, reach[cell]) for cell in position.stars if cell in reach]
    claimed = _claimed_by_them(ours, theirs)
    return max(
        (_one_star(position, steps, decay) for cell, steps in ours if cell != claimed),
        default=0.0,
    )


def _one_star(position: Position, steps: int, decay: float) -> float:
    """A star `steps` away: what it pays on the way in, plus the cover it
    would buy that we do not already hold."""
    gained = _cover_value(position, STAR_TURNS) - _cover_value(position, position.invincible)
    return (STAR_POINTS * position.multiplier + max(0.0, gained)) * decay ** steps


def _multiplier_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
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
    return _held_multiplier(position) + _pickup_value(position, reach, theirs, decay)


def _held_multiplier(position: Position) -> float:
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
    steps = position.multiplier - position.their_multiplier
    return steps * _remaining_food(position, 0)


def _pickup_value(
    position: Position,
    reach: dict[Cell, int],
    theirs: dict[Cell, int] | None,
    decay: float,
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
            _one_pickup(position, steps, decay)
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


def _one_pickup(position: Position, steps: int, decay: float) -> float:
    return (MULTIPLIER_POINTS + _remaining_food(position, steps)) * decay ** steps


def _remaining_food(position: Position, steps: int) -> float:
    """What one step of multiplier gets to multiply: every digit there is
    still time to eat after `steps` moves, at the average face value of a
    bite. Zero once the match is too short to eat again, which is when a
    pickup really is worth only its 50.

    The horizon is the move budget, and v7 put it back there. In between
    it was the shorter run until somebody's lead passed 1500 and they
    ended the match by dying, which was the right horizon for exactly as
    long as dying ended matches. It doesn't, so this doesn't.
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

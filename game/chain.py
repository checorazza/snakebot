"""Planning a run of bites as the race it is.

The board always holds five consecutive digits and the edible one is the
digit that run starts at, so the next five pieces we need are on the board
at all times, in order (`game.sequence`). There is one cycle, shared:
whoever takes the edible digit slides the window on for *both* snakes. The
food half of the game is therefore a race, and this module prices a
position by playing that race out.

Two snakes, five digits, in order. For each digit, whoever can step onto
it first -- once it has become edible, so a snake that arrives early
waits beside it -- takes it and now stands there; the other is assumed to
have spent the time heading for the digit after. The bites we are
predicted to win are summed, each discounted by `decay ** turns`, so a
digit we take in three moves is worth more than one we take in twelve,
and one the opponent will beat us to is worth nothing however close we
stand to it -- what it is worth is being first to the one *after* it,
which is already on the board.

The first digit is the exception, and it is soft rather than settled: the
two plans -- we get it, they get it -- are weighted by how likely each is
to arrive first. Being two steps behind still leaves something to gain by
closing to one, because real opponents hesitate, detour and stop to avoid
each other (the logged opponent sat within two cells of an edible digit
for a hundred turns without taking it); being far behind sends us to the
next digit instead of into a race we cannot win.

A third plan suggests itself and does not survive measurement, so it is
written down here rather than tried again. Since the cycle is shared,
taking a digit hands the opponent the dearer one behind it, and eleven
logged matches show the bot on the wrong side of that: 57% of its bites
on digits 1-4 against the opponent's 50%, 428 points a bite against 465.
So: *decline* a cheap digit we would win, and be first to the next.

It was built, priced as a certainty against the blended race above, and
measured three ways. It changes 0.67% of the moves on the logged boards,
it is indistinguishable from a mirror in 400 games of self-play (51.0%
against the mirror's own 51.2%), and it costs about two points against
the frozen bot (72.2% against 74.0%, the same at either margin tried).

The reason is structural, and worth understanding before reaching for
this again. Declining only pays when the opponent takes the digit *soon*
-- otherwise the whole run behind it is discounted into nothing -- and a
snake that takes it soon is a snake that was going to beat us to it,
which the blend above already prices by sending us to the next digit.
"We would win this race but should stand aside" needs the opponent both
near the digit and slower than us, which is very nearly a contradiction.
The blend was already doing the work.

What this replaced, and why. The previous term valued the run from the
edible digit onward, discounted `0.5 ** steps`, regardless of the
opponent. Steep enough to stop the bot committing to a five-bite route
across the board, it also left the term with no gradient at all past six
or seven steps: at ten steps a 3 was worth 0.20 points against a
territory term that moved by five for a single step sideways. In the
logged losses the bot looped through the same four or five cells for
100-plus turns with the edible digit ten to fifteen steps away, eating
nothing -- 150-249 over a full game in one, 448-150 in another, where the
opponent did the same. Against a bot that beelines, a term that only sees
nearby food costs little; against one that races properly it costs the
whole game.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from game.sequence import CORRECT_DIGIT_POINTS, WINDOW, window_order

Cell = tuple[int, int]

# One link per piece on the board is the most a chain can ever have.
MAX_LINKS = WINDOW

# How much a bite is discounted per turn away. Swept with the race model
# in place -- see docs/algoritmo.md for the table.
DEFAULT_DECAY = 0.90

# How sharply the first digit's race is decided, in turns. The chance we
# get there first is a logistic in (their arrival - ours - 0.5) / this.
#
# It was 0.7, fitted when a board was 12 to 20 a side: one turn ahead
# read as two-to-one, three turns ahead as near-certain. v8 grew the
# board to 20-30 and that number stopped describing anything. Checked
# against the 99 window races in the five logged matches of 17 Oct:
#
#   their lead   races   we won   the 0.7 model said
#          -4      32       3%                   0%
#          -2      15       0%                   3%
#           0       3      67%                  33%
#          +2       4      75%                  89%
#          +4      28      86%                  99%
#
# Overconfident at both tails, and the tails are where the races are:
# **60 of the 99 started at a margin of four turns or more**, where a
# softness of 0.7 has saturated and a step nearer changes the odds by
# nothing at all. The blend in `best_chain` is `odds * win + (1 - odds)
# * lose`, so a saturated `odds` contributes no gradient and the term
# stops distinguishing the moves that win the race from the ones that
# do not.
#
# 2.5 is the least-squares fit over those 99 races (Brier 0.115 against
# 0.130), and the shape it gives matches what a big board does to a
# race: with three to five copies of every digit, a wall, two snakes and
# four hundred moves, a four-turn lead is worth about six-to-one and not
# ninety-nine-to-one.
RACE_SOFTNESS = 2.5

# A bite we reach before it is edible is discounted by the turn we could
# actually take it on, not by when we arrive beside it -- so stepping
# nearer to a digit that is not yet edible changes its value by nothing
# at all. `EARLY_ARRIVAL_CREDIT` is the fraction of that wait we hand
# back, and it ships at zero.
#
# Zero because crediting it is a recorded failure, not an untried idea.
# Over 200 games against the frozen bot, crediting half the wait cut our
# bites from 6.2 a game to 4.8 and raised our deaths from 19 to 32 (win
# rate 62% to 52%); crediting all of it, 4.4 bites and 42 deaths. It sends
# the bot to wait beside the *next* digit, and against an opponent who
# hesitates over the current one both snakes then stand still.
#
# What the v8 logs add is the cost of the other side of that trade, which
# nobody had measured. Across 163 window races in the eight logged
# matches, a race we start nearer we win 84% of the time and a race we
# start further we win 10%: it is settled at the start line. And the
# start line for digit N+1 is run while N is still being contested, since
# N+1's copies have been on the board since four bites earlier and do not
# move. The opponent plays that and we do not -- during races we went on
# to win, they closed two steps on N+1 while we lost one; during races we
# lost, we closed one and they held. Winning a race costs us three steps
# of the next one.
#
# So the knob is here, measurable, and off. Turning it on is re-running
# an experiment that failed under v5 rules; what has changed is that v6
# put three to five copies of every digit on the board -- there is no
# single cell left to camp -- and that the opponent this is losing to does
# not hesitate. Neither of those makes it work. They only make it worth
# measuring again, with `training.tuning.with_early_credit`.
EARLY_ARRIVAL_CREDIT = 0.0

# The discount stands for what else the time could earn -- digits the
# opponent takes meanwhile, digits that appear nearer -- and while nobody
# is eating, that is nothing. Once the opponent has stalled for this many
# turns (`game.hesitation`) the discount per turn is halved, and it keeps
# easing the longer they stall: at 0.90 a 1 eight steps off with the rest
# of the window twenty steps beyond it is worth 43 points plus ten for the
# 2, which no territory term lets the bot cross a board for; at twenty
# stalled turns the same run is worth three times that, and the bot goes
# and opens the window. Keying this off the window standing still instead,
# with 30 turns to halve, measured a bite a game fewer against the camper
# (5.0 against 7.0); against a racer a stall this long never happens.
TEMPO_TURNS = 10

# Largest logistic argument worth evaluating; past it the answer is 0 or 1
# to machine precision, and exp would overflow long before a board's
# longest path could get it there.
_LOGISTIC_LIMIT = 60.0


@dataclass(frozen=True)
class Chain:
    """The bites we are predicted to win, in the order we would take
    them, and what they are worth from where we stand."""

    cells: tuple[Cell, ...]
    value: float
    # Where to head when `cells` is empty -- the nearest digit of the
    # window, though we are not expected to get it. Read via `target`.
    fallback: Cell | None = None

    @property
    def target(self) -> Cell:
        """The bite to actually head for. The rest of the chain is why."""
        return self.cells[0] if self.cells else self.fallback


def best_chain(
    digits: dict[Cell, int],
    wanted: int,
    reach: dict[Cell, int],
    decay: float | None = None,
    their_reach: dict[Cell, int] | None = None,
    their_delay: int = 0,
    horizon: int | None = None,
    softness: float | None = None,
    early_credit: float | None = None,
) -> Chain | None:
    """What the board's food is worth to us, or None when we can reach
    none of the five digits at all -- walled off behind a body.

    `reach`/`their_reach` are BFS distances from each head; `their_reach`
    None means there is no opponent, and the race is ours alone.
    `their_delay` is how many turns the opponent has spent not going for
    the edible digit (`game.hesitation`), and is added to their arrival
    at every digit of the window: a snake that has sat out the current
    digit is expected to sit out the next ones too. It was applied to the
    current digit alone at first, and that made standing beside it worth
    more than eating it -- the run was priced with the opponent stalled
    while the digit was on the board, and with them racing at full speed
    the moment we had taken it, so the promise outweighed the bite and
    the bot hovered next to the digit for a hundred turns. The same
    count eases the discount (`TEMPO_TURNS`). `horizon` is how many
    moves we have left in the game; a bite we could only take after that
    is worth nothing, and so is everything behind it.
    """
    order = window_order(wanted)
    reachable = _reachable(order, digits, reach)
    if not reachable:
        return None
    standing = _Standing.at_the_start(reach, their_reach, their_delay, early_credit)
    odds = standing.first_digit_odds(_cells_of(digits, order[0]), softness)
    decay = _tempo_decay(DEFAULT_DECAY if decay is None else decay, their_delay)
    win = _race(order, digits, standing, decay, horizon, first_to_us=True)
    lose = _race(order, digits, standing, decay, horizon, first_to_us=False)
    likelier = win if odds >= 0.5 else lose
    return Chain(
        cells=likelier.cells,
        value=odds * win.value + (1 - odds) * lose.value,
        fallback=min(reachable, key=reach.__getitem__),
    )


def _reachable(order: tuple[int, ...], digits: dict[Cell, int], reach: dict[Cell, int]) -> list[Cell]:
    """The window's cells we can get to at all, in the order they become
    edible."""
    return [cell for digit in order for cell in _cells_of(digits, digit) if cell in reach]


@dataclass(frozen=True)
class _Bite:
    """One snake's best shot at a digit: the turn it could bite on, and
    which copy of the digit."""

    # Fractional once `EARLY_ARRIVAL_CREDIT` is on: a wait handed back in
    # part lands between two turns.
    turn: float
    cell: Cell


@dataclass(frozen=True)
class _Runner:
    """One snake in the race: its BFS from where it really is, and -- once
    it has taken a digit -- the cell it now stands on and the turn it got
    there. Distances from a cell it has moved to are Manhattan, which the
    old two-hop target selection found close enough for ranking; a cell
    its BFS never reached stays out of reach, since a body in the way
    doesn't move far in a few turns."""

    reach: dict[Cell, int]
    spot: Cell | None = None
    time: float = 0

    def steps_to(self, cell: Cell) -> int | None:
        if cell not in self.reach:
            return None
        return self.reach[cell] if self.spot is None else _manhattan(self.spot, cell)

    def earliest(
        self,
        cells: list[Cell],
        edible_from: int,
        delay: int = 0,
        early_credit: float | None = None,
    ) -> _Bite | None:
        """The soonest this snake could bite one of `cells`, none of them
        edible before `edible_from` -- a snake that arrives early waits
        beside it -- and not before `delay` more turns of dawdling. None
        if it can reach none.

        `early_credit` hands back that fraction of the wait, which is the
        only thing that makes being nearer to a digit that is not yet
        edible worth anything. See `EARLY_ARRIVAL_CREDIT`.
        """
        credit = EARLY_ARRIVAL_CREDIT if early_credit is None else early_credit
        bites = []
        for cell in cells:
            steps = self.steps_to(cell)
            if steps is None:
                continue
            arrival = self.time + steps + delay
            waiting = max(0, edible_from + 1 - arrival)
            bites.append(_Bite(max(arrival, edible_from + 1) - credit * waiting, cell))
        return min(bites, key=lambda bite: bite.turn, default=None)

    def having_eaten(self, cell: Cell, time: float) -> "_Runner":
        return _Runner(self.reach, cell, time)


@dataclass(frozen=True)
class _Standing:
    """Where the race stands between two digits: both runners, the turn
    the last digit went on, and who took it."""

    ours: _Runner
    theirs: _Runner | None
    edible_from: int = 0
    we_ate_last: bool = False
    # Turns the opponent is expected to keep stalling before each digit;
    # carried through `after`, since a snake that has sat out one digit
    # is expected to sit out the next (see `best_chain`).
    their_delay: int = 0
    # See `EARLY_ARRIVAL_CREDIT`; None takes the module's own value.
    early_credit: float | None = None

    @classmethod
    def at_the_start(
        cls,
        reach: dict[Cell, int],
        their_reach: dict[Cell, int] | None,
        their_delay: int = 0,
        early_credit: float | None = None,
    ) -> "_Standing":
        theirs = None if their_reach is None else _Runner(their_reach)
        return cls(
            _Runner(reach), theirs, their_delay=their_delay, early_credit=early_credit
        )

    def first_digit_odds(self, cells: list[Cell], softness: float | None = None) -> float:
        return _win_probability(*self._bites_for(cells), softness=softness)

    def contest(self, cells: list[Cell], forced: bool | None) -> tuple[_Bite | None, bool]:
        """Who takes the next digit and when: `forced` settles it, or
        else whoever can bite first. A dead heat goes to whoever did
        *not* take the previous digit -- they are the one waiting beside
        this one while the eater is still moving off the last."""
        mine, rival = self._bites_for(cells)
        we_win = _ahead(mine, rival, ties_to_us=not self.we_ate_last) if forced is None else forced
        return (mine if we_win else rival), we_win

    def after(self, bite: _Bite, we_win: bool) -> "_Standing":
        if we_win:
            ours, theirs = self.ours.having_eaten(bite.cell, bite.turn), self.theirs
        else:
            ours, theirs = self.ours, self.theirs.having_eaten(bite.cell, bite.turn)
        return _Standing(
            ours, theirs, bite.turn, we_win, self.their_delay, self.early_credit
        )

    def _bites_for(self, cells: list[Cell]) -> tuple[_Bite | None, _Bite | None]:
        mine = self.ours.earliest(cells, self.edible_from, early_credit=self.early_credit)
        if self.theirs is None:
            return mine, None
        return mine, self.theirs.earliest(
            cells, self.edible_from, self.their_delay, self.early_credit
        )


@dataclass(frozen=True)
class _Outcome:
    cells: tuple[Cell, ...]
    value: float


def _race(
    order: tuple[int, ...],
    digits: dict[Cell, int],
    standing: _Standing,
    decay: float,
    horizon: int | None,
    first_to_us: bool,
) -> _Outcome:
    """Play the window out with the first digit going to whichever side
    `first_to_us` says, and sum up what the bites we take are worth."""
    cells, value = [], 0.0
    for digit, bite in _our_bites(order, digits, standing, horizon, first_to_us):
        value += digit * CORRECT_DIGIT_POINTS * decay ** bite.turn
        cells.append(bite.cell)
    return _Outcome(tuple(cells), value)


def _our_bites(
    order: tuple[int, ...],
    digits: dict[Cell, int],
    standing: _Standing,
    horizon: int | None,
    first_to_us: bool,
):
    """The (digit, bite) pairs that fall to us, in order, as the race
    plays out digit by digit. Stops at the first digit nobody can reach,
    or that nobody can reach before the game ends."""
    forced: bool | None = first_to_us
    for digit in order:
        bite, we_win = standing.contest(_cells_of(digits, digit), forced)
        forced = None  # only the first digit is settled from outside
        if bite is None or _too_late(bite, horizon):
            return
        if we_win:
            yield digit, bite
        standing = standing.after(bite, we_win)


def _too_late(bite: _Bite, horizon: int | None) -> bool:
    return horizon is not None and bite.turn > horizon


def _tempo_decay(decay: float, their_delay: int) -> float:
    """The discount per turn, eased for how long the opponent has been
    stalling: `TEMPO_TURNS` stalled turns halve the discount, twice that
    cuts it to a third, and so on towards face value."""
    return 1 - (1 - decay) / (1 + their_delay / TEMPO_TURNS)


def _ahead(mine: _Bite | None, rival: _Bite | None, ties_to_us: bool) -> bool:
    if mine is None:
        return False
    if rival is None or mine.turn < rival.turn:
        return True
    return ties_to_us and mine.turn == rival.turn


def _win_probability(
    mine: _Bite | None, rival: _Bite | None, softness: float | None = None
) -> float:
    """How likely we are to take the first digit, from the two arrival
    turns. Certain when only one side can reach it at all."""
    if mine is None:
        return 0.0
    if rival is None:
        return 1.0
    margin = (rival.turn - mine.turn - 0.5) / (softness or RACE_SOFTNESS)
    return 1.0 / (1.0 + math.exp(-max(-_LOGISTIC_LIMIT, min(_LOGISTIC_LIMIT, margin))))


def _cells_of(digits: dict[Cell, int], digit: int) -> list[Cell]:
    return [cell for cell, value in digits.items() if value == digit]


def _manhattan(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

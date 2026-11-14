"""How the bot plays the v11 cube.

The flat search (`game.search`) assumes it can see the whole board and
answers the rival move by move. In the cube the rival is usually out of
sight and so is most of the food, so this is a different kind of player:

1. Remember what has been seen (`game.cube_memory`).
2. Find the shortest paths to everything known (`game.cube_paths`).
3. Price each of the six moves: the best run of prizes that starts with
   it, plus what its new plane may reveal, minus what it may cost.

The cost has a part the flat bot never needed. A bomb can be one step
from the head and on none of the three planes, so ground that was never
seen carries a small chance of losing the whole score.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from bot.strategy import Play, Strategy
from game.board import FOOD_MARKERS, MULTIPLIER_MARKER, SHOT_FOOD_MARKER, STAR_MARKER, TAIL_FOOD
from game.bombs import blast_cost, still_armed
from game.crash import crash_cost
from game.cube import Cell, CubeDirection, around, in_bounds, manhattan, step
from game.cube_memory import CubeMemory
from game.cube_paths import DIRECTIONS, neighbours, paths_from, room
from game.direction import Direction
from game.sequence import CORRECT_DIGIT_POINTS, MULTIPLIER_POINTS, WRONG_DIGIT, following
from game.shooting import SHOT_COST, SHOT_FOOD_POINTS, SHOT_MARGIN, can_shoot, cuts
from game.star import STAR_POINTS

# An average digit, which is what a multiplier step raises.
AVERAGE_BITE = 455.0
# The chance that a cell nobody has looked at holds a big or a small bomb:
# 6 and 15 of them (v11) in 8000 cells.
BIG_BOMB_ODDS = 6 / 8000
SMALL_BOMB_ODDS = 15 / 8000
# How much of a severed snake we count on eating before its owner does.
SCRAPS_SHARE = 0.5
# How far ahead the planes a direction will reveal are worth counting.
GLIMPSE_STEPS = 3
# Prizes considered as the first stop of a run.
FIRST_STOPS = 14


@dataclass(frozen=True)
class CubeWeights:
    """The numbers worth measuring (see `training.cube_arena`)."""

    decay: float = 0.93  # what a prize keeps of its value per move of distance
    links: int = 4  # how many prizes a run plans ahead
    turns_per_bite: float = 12.0  # how often we expect to eat a digit
    star: float = 150.0  # what fifty free turns are worth, per multiplier step
    # What a plane of unseen cells is worth, in bites. Only a tie-breaker:
    # at 0.10 it won 28 of 68 games against not exploring, which proves
    # neither that it hurts nor that it helps.
    explore: float = 0.001
    contested: float = 0.4  # what is left of a prize the rival reaches first
    remember: bool = True  # False forgets every turn: the control


@dataclass(frozen=True)
class Prize:
    cell: Cell
    kind: str
    value: float


class CubeStrategy(Strategy):
    def __init__(self, weights: CubeWeights | None = None):
        self._weights = weights or CubeWeights()
        self._memories: dict[str, CubeMemory] = {}

    def choose_direction(self, state) -> Direction | CubeDirection:
        return self.choose_play(state).direction

    def choose_play(self, state) -> Play:
        memory = self._memory_for(state)
        memory.observe(state)
        turn = self._look_at(state, memory)
        shot = turn.best_shot()
        play = Play(shot, shoot=True) if shot else Play(turn.best_move())
        # Neither a shot nor a bump while invincible counts as a crash.
        memory.stood_still_on_purpose = play.shoot or state.invincible > 0
        return play

    def forget(self, game_id: str) -> None:
        self._memories.pop(game_id, None)

    def _look_at(self, state, memory: CubeMemory) -> CubeTurn:
        """The turn to decide. `training.cube_rivals` swaps it to get
        players that want something else."""
        return CubeTurn(state, memory, self._weights)

    def _memory_for(self, state) -> CubeMemory:
        memory = self._memories.setdefault(state.game_id, CubeMemory(state.side))
        if not self._weights.remember:
            memory.items.clear()
            memory.seen.clear()
        return memory


class CubeTurn:
    """One decision: the position as remembered, and the price of each move."""

    # What a shot has to earn beyond its cost.
    shot_margin = SHOT_MARGIN

    def __init__(self, state, memory: CubeMemory, weights: CubeWeights):
        self._state = state
        self._memory = memory
        self._weights = weights
        self._free = state.invincible > 0  # nothing costs points
        self._turns = state.moves_left or 200
        self._solid = set(memory.body) | memory.strays | set(memory.walls) | set(memory.rival)
        self._blast = set() if self._free else memory.blast_zone()
        self._paths = paths_from(memory.head, memory.size, self._solid | self._blast | self._wrong_digits())
        self._no_big, self._no_bomb = self._known_ground()

    # -- choosing ------------------------------------------------------

    def best_move(self) -> CubeDirection:
        gains = self._gains()
        worth = {
            direction: gains[index] + self._lure(direction) - self._cost(direction)
            for index, direction in enumerate(DIRECTIONS)
        }
        return max(worth, key=worth.get)

    def best_shot(self) -> CubeDirection | None:
        """The shot that pays for itself by a clear margin, if there is one."""
        if not can_shoot(self._state.my_score) or not cuts(self._state.their_invincible > 0):
            return None
        payoffs = {direction: self._scraps(self._line_of_fire(direction)) for direction in DIRECTIONS}
        best = max(payoffs, key=payoffs.get)
        return best if payoffs[best] >= SHOT_COST + self.shot_margin else None

    # -- what a move wins ----------------------------------------------

    def _gains(self) -> list[float]:
        """The best run of prizes that begins with each direction."""
        gains = [0.0] * len(DIRECTIONS)
        prizes = self._prizes()
        for first in self._first_stops(prizes):
            value = self._run_value(first, prizes)
            for index in range(len(DIRECTIONS)):
                if self._paths.starts_with(first.cell, index):
                    gains[index] = max(gains[index], value)
        return gains

    def _first_stops(self, prizes: list[Prize]) -> list[Prize]:
        distance = self._paths.distance
        return sorted(
            (prize for prize in prizes if self._can_be_next(prize)),
            key=lambda prize: -prize.value * self._weights.decay ** distance[prize.cell],
        )[:FIRST_STOPS]

    def _can_be_next(self, prize: Prize) -> bool:
        """In reach before the match ends, and not a digit out of turn --
        which only an invincible snake could walk over anyway."""
        if prize.kind in FOOD_MARKERS and prize.kind != str(self._memory.wanted):
            return False
        return self._paths.distance.get(prize.cell, self._turns + 1) <= self._turns

    def _run_value(self, first: Prize, prizes: list[Prize]) -> float:
        """What `first` and the prizes after it pay, each one discounted by
        the moves it takes to get there."""
        clock = self._paths.distance[first.cell]
        run = _Run(first, clock, self._memory.wanted, self._weights.decay)
        for _ in range(self._weights.links - 1):
            following_stop = run.next_stop(prizes, self._turns)
            if following_stop is None:
                break
            run.take(following_stop)
        return run.total

    def _prizes(self) -> list[Prize]:
        prizes = []
        for cell, kind in self._memory.items.items():
            value = self._price(kind)
            if value > 0:
                prizes.append(Prize(cell, kind, value * self._odds(cell)))
        return prizes

    def _price(self, kind: str) -> float:
        """What eating one of these pays when it is its turn to be eaten."""
        multiplier = self._state.multiplier
        if kind in FOOD_MARKERS:
            return int(kind) * CORRECT_DIGIT_POINTS * multiplier
        if kind == MULTIPLIER_MARKER:
            return MULTIPLIER_POINTS + AVERAGE_BITE * self._turns / self._weights.turns_per_bite
        if kind == STAR_MARKER:
            return (STAR_POINTS + self._weights.star) * multiplier
        return SHOT_FOOD_POINTS * multiplier if self._edible_scrap(kind) else 0.0

    def _edible_scrap(self, kind: str) -> bool:
        return kind in (SHOT_FOOD_MARKER, TAIL_FOOD[self._state.side])

    def _odds(self, cell: Cell) -> float:
        """How much of a prize to count on, given where the rival was seen."""
        near = self._memory.rival_near()
        if near is None:
            return 1.0
        head, age = near
        theirs = max(manhattan(head, cell) - age, 0)
        return self._weights.contested if theirs < self._paths.distance.get(cell, 0) else 1.0

    # -- what a move may reveal ----------------------------------------

    def _lure(self, direction: CubeDirection) -> float:
        """What draws us a certain way besides the prizes we know of."""
        return self._glimpse(direction)

    def _glimpse(self, direction: CubeDirection) -> float:
        """Every step along an axis swaps one plane for the next one over.
        A plane of unseen cells is worth a fraction of a bite."""
        value = 0.0
        cell = self._memory.head
        for steps in range(1, GLIMPSE_STEPS + 1):
            cell = step(cell, direction)
            if cell in self._solid or not in_bounds(cell, self._memory.size):
                break
            value += self._weights.decay ** steps * self._unseen(cell, direction)
        return value * self._weights.explore * AVERAGE_BITE * self._state.multiplier

    def _unseen(self, cell: Cell, direction: CubeDirection) -> float:
        """The fraction of the plane through `cell`, across `direction`,
        that has never been in view."""
        axis = [change != 0 for change in direction.delta].index(True)
        plane = _plane(cell, axis, self._memory.size)
        return len(plane - self._memory.seen) / len(plane)

    # -- what a move costs ---------------------------------------------

    def _cost(self, direction: CubeDirection) -> float:
        cell = step(self._memory.head, direction)
        if not in_bounds(cell, self._memory.size) or cell in self._solid:
            return self._bump_cost(cell)
        return self._fine(cell) + self._blast_risk(cell) + self._squeeze(cell)

    def _bump_cost(self, cell: Cell) -> float:
        """A crash, or for an invincible snake a wasted turn -- unless it
        rams the rival, which cuts them for free."""
        if self._free:
            return 1.0 - self._scraps(cell)
        score = self._state.my_score
        lost = max(len(self._memory.body) - 3, 0) * SHOT_FOOD_POINTS
        return crash_cost(score, first=self._memory.crashes == 0) + lost + 1.0

    def _fine(self, cell: Cell) -> float:
        marker = self._memory.items.get(cell, "")
        wrong = marker in FOOD_MARKERS and marker != str(self._memory.wanted)
        return float(-WRONG_DIGIT) if marker and wrong and not self._free else 0.0

    def _blast_risk(self, cell: Cell) -> float:
        """The score a bomb would take, times the chance of one going off."""
        if self._free or not still_armed(self._state.remaining_moves or None):
            return 0.0
        if cell in self._blast:
            return float(blast_cost(self._state.my_score))
        big = self._hiding_places(cell, 2, self._no_big)
        small = self._hiding_places(cell, 1, self._no_bomb)
        return (big * BIG_BOMB_ODDS + small * SMALL_BOMB_ODDS) * blast_cost(self._state.my_score)

    def _hiding_places(self, cell: Cell, reach: int, known: set[Cell]) -> int:
        """How many cells within `reach` could hold a bomb we never saw."""
        unknown = set(around(cell, reach)) - known
        return sum(1 for near in unknown if in_bounds(near, self._memory.size))

    def _known_ground(self) -> tuple[set[Cell], set[Cell]]:
        """The cells that cannot hide a bomb. One in reach of our own head
        would already have gone off."""
        no_big, none = self._memory.bomb_free()
        no_big.update(around(self._memory.head, 2))
        none.update(around(self._memory.head, 1))
        return no_big, none

    def _squeeze(self, cell: Cell) -> float:
        """The price of a pocket: nothing when there is room for the whole
        snake, close to a crash when there is almost none."""
        needed = len(self._memory.body) + 8
        found = room(cell, self._memory.size, self._solid, needed)
        if found >= needed or self._free:
            return 0.0
        return crash_cost(self._state.my_score, self._memory.crashes == 0) * (1 - found / needed)

    # -- cutting the rival ---------------------------------------------

    def _line_of_fire(self, direction: CubeDirection) -> Cell | None:
        """The first cell of the rival a shot this way would hit. The whole
        line is always in view: it runs along two of our planes."""
        cell = step(self._memory.head, direction)
        while in_bounds(cell, self._memory.size) and cell not in self._memory.walls:
            if self._memory.rival.get(cell) == self._memory.turn:
                return cell
            cell = step(cell, direction)
        return None

    def _scraps(self, hit: Cell | None) -> float:
        """What the cells cut off behind `hit` are worth to us."""
        if hit not in self._memory.rival:
            return 0.0
        return self._severed(hit) * SHOT_FOOD_POINTS * self._state.multiplier * SCRAPS_SHARE

    def _severed(self, hit: Cell) -> int:
        """How many known cells hang from `hit`, away from their head. With
        the head out of sight, half of what we know about."""
        rival = self._memory.rival
        if self._memory.rival_head not in rival:
            return len(rival) // 2
        depth = _depths(self._memory.rival_head, rival, self._memory.size)
        return sum(1 for steps in depth.values() if steps >= max(depth.get(hit, 1), 1))

    def _wrong_digits(self) -> set[Cell]:
        if self._free:
            return set()
        wanted = str(self._memory.wanted)
        items = self._memory.items.items()
        return {cell for cell, marker in items if marker in FOOD_MARKERS and marker != wanted}


class _Run:
    """A run of prizes under construction. Eating the wanted digit clears
    every copy of it and puts the next one in play."""

    def __init__(self, first: Prize, clock: int, wanted: int, decay: float):
        self._decay = decay
        self._clock = clock
        self._wanted = wanted
        self._taken: set[Cell] = set()
        self._at = first.cell
        self.total = 0.0
        self.take((first, 0))

    def take(self, stop: tuple[Prize, int]) -> None:
        prize, steps = stop
        self._clock += steps
        self._at = prize.cell
        self._taken.add(prize.cell)
        self.total += prize.value * self._decay ** self._clock
        if prize.kind in FOOD_MARKERS:
            self._wanted = following(self._wanted)

    def next_stop(self, prizes: list[Prize], turns: int) -> tuple[Prize, int] | None:
        reachable = [
            (prize, manhattan(self._at, prize.cell)) for prize in prizes if self._in_play(prize)
        ]
        in_time = [stop for stop in reachable if self._clock + stop[1] <= turns]
        return max(in_time, key=lambda stop: stop[0].value * self._decay ** stop[1], default=None)

    def _in_play(self, prize: Prize) -> bool:
        if prize.cell in self._taken:
            return False
        return prize.kind not in FOOD_MARKERS or prize.kind == str(self._wanted)


def _plane(cell: Cell, axis: int, size: Cell) -> set[Cell]:
    """Every cell that shares `cell`'s place along `axis`."""
    spans = [range(side) for side in size]
    spans[axis] = range(cell[axis], cell[axis] + 1)
    return set(product(*spans))


def _depths(head: Cell, cells: dict[Cell, int], size: Cell) -> dict[Cell, int]:
    """Steps from `head` to each of `cells`, walking only over them."""
    depth = {head: 0}
    frontier = [head]
    for cell in frontier:
        for near in neighbours(cell, size):
            if near in cells and near not in depth:
                depth[near] = depth[cell] + 1
                frontier.append(near)
    return depth

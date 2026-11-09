"""An offline copy of the real server, so a change to `bot.strategy` or
`bot.tactics` can be measured over hundreds of games instead of argued about.

Every rule here was read back out of `logs/` rather than from the
challenge documentation, which doesn't spell the Snake variant out:

* The board is dealt per match, each side drawn between 12 and 20 and not
  necessarily square, with exactly five food on it at all times -- a
  piece that gets eaten is replaced the same turn, so the count never
  moves.
* The five pieces are always five *consecutive* digits, counting 1..9 and
  wrapping -- `12345`, `45678`, `89123`. The edible one is the digit that
  run starts at, so the board states it outright, and there is a single
  shared cycle: whoever takes it banks `digit * 100` and slides the run on
  by one for *both* snakes, so a fresh digit five places ahead appears.
  Taking any of the other four costs 500, moves nothing, and doesn't even
  consume the piece -- the same value reappears elsewhere. All of it read
  off 26 logged matches; see `game.sequence`.
* Both snakes start three cells long and point at each other: A on row 1
  with its head at column 2, B on the second-to-last row with its head
  three columns from the right. On 15x15 that is exactly the (1,2) and
  (13,12) seen in the logs; on other shapes it is the same arrangement
  rotated 180 degrees, which is an assumption -- no non-square match has
  been logged yet.
* 400 moves in total, played **alternately**: A moves at
  `remaining_moves` 400, B at 399, A at 398, and so on -- 200 each. That
  the sides alternate rather than move at once is the whole reason
  `game.safety`'s contested cells matter: the opponent always answers our
  move before we get another one.
* A snake's tail advances every move, and its length only ever goes up:
  it keeps the tail cell on the move that eats, and never shrinks. Length
  is therefore always 3 + whatever it has eaten.
* Two `X` multiplier pickups sit on the board alongside the food, and a
  taken one is replaced the same turn, so the count never moves. Taking
  one pays a flat 50, does **not** grow the snake, and raises that
  snake's score multiplier by one step for the rest of the match. The
  multiplier is per side, permanent, and multiplies food points only --
  a correct digit pays `digit * 100 * multiplier`, while the 50, the +1
  a plain move pays and the 500-point fine are all flat. Both sides
  start at x1 and the payload states them as `multiplier_1`/
  `multiplier_2`, which is the only part of the position a bot cannot
  read off the board.
* Scoring: +1 for surviving a turn, or the digit's worth *instead* of
  that +1 on the turn that eats. (Read off the logged score deltas back
  when food was unnumbered: over one 150-turn match they were +1 on 116
  turns and +100 on the 15 that ate, and the final 1635 is exactly
  150 + 99x15. Whether a wrong digit's -500 likewise replaces the +1 or
  is charged on top of it is unconfirmed, and worth one point either
  way.) Dying costs the dead snake 500 and pays the survivor 1000 -- a
  1500-point swing, which is why `bot.tactics` spends so much of its
  attention on not dying.

Run a comparison with:

    python -m training.arena tactical greedy --games 200
"""
from __future__ import annotations

import argparse
import random
from dataclasses import dataclass, field

from bot.strategy import GreedyStrategy, LookaheadStrategy, Strategy, TrapDetectionStrategy
from bot.tactics import TacticalStrategy
from game.direction import Direction, step
from game.sequence import (
    FIRST_MULTIPLIER,
    FIRST_WANTED,
    MULTIPLIER_POINTS,
    after_eating,
    after_pickup,
    following,
    score_for,
)
from bot.strategy import Play
from game.board import SHOT_FOOD_MARKER, STAR_MARKER, TAIL_FOOD, Board
from game.snake import markers
from game.star import (
    FIRST_STAR_ROUND,
    FRENZY_STARS,
    RESPAWN_ROUNDS,
    STAR_POINTS,
    after_a_turn,
    after_eating as star_restart,
    fair_cells,
    in_frenzy,
    is_invincible,
)
from game.shooting import (
    INVALID_ACTION,
    cuts,
    SHOT_COST,
    SHOT_FOOD_POINTS,
    can_shoot,
    hit_cell,
    severed,
)
from game import search
from game.state import TurnState
from game.bombs import (
    BIG_BOMB,
    BIG_BOMBS,
    SMALL_BOMB,
    SMALL_BOMBS,
    blast_zone,
    score_after_blast,
    still_armed,
    triggered,
)
from game.crash import (
    TAIL_FOOD_POINTS,
    is_lost,
    kept,
    score_after_crash,
    shed,
)
from game.walls import MAX_WALL, shrunk
from training.camper import CamperStrategy, make_dawdler, make_farmer, make_hoverer
from training.tuning import (
    with_budget,
    with_decay,
    with_early_credit,
    with_pickup_weight,
    with_shot_margin,
    with_softness,
)

# Each dimension is drawn independently per match, so games are played on
# tall boards, wide boards and square ones in the proportions the real
# server deals them.
Cell = tuple[int, int]

MIN_SIDE = 20  # v8, 14 Oct 2026: 12-20 before, grown to leave room round bombs
MAX_SIDE = 30

FOOD_ON_BOARD = 5  # distinct values in the window, not cells
# v6, 30 Sep 2026: how many copies of each of those five the board holds.
MIN_COPIES = 3
MAX_COPIES = 5
PICKUPS_ON_BOARD = 2
PICKUP_MARKER = "X"
WALL_MARKER = "#"


def following_n(digit: int, times: int) -> int:
    """`times` steps along the cycle from `digit`."""
    for _ in range(times):
        digit = following(digit)
    return digit


TOTAL_MOVES = 400  # v7, 7 Oct 2026: 200 moves a side, up from 150

TURN_POINTS = 1
# v7 (7 Oct 2026) retired both of these. A crash pays the dead snake's
# penalty out of its own score as it happens -- all of it the first time,
# 500 after (`game.crash`) -- and pays the survivor nothing at all. They
# are kept only so the tests that pinned the old numbers can say so.
DEATH_PENALTY = -500  # superseded: see game.crash.LATER_CRASH
SURVIVOR_BONUS = 0  # v7: the opponent gets nothing for your crash

SIDES = ("A", "B")
_OTHER = {"A": "B", "B": "A"}

STRATEGIES = {
    "tactical": TacticalStrategy,
    "greedy": GreedyStrategy,
    "trap": TrapDetectionStrategy,
    "lookahead": LookaheadStrategy,
    "camper": CamperStrategy,  # the logged opponent's habits, see training/camper.py
    "dawdler": make_dawdler,
    "hoverer": make_hoverer,
    "farmer": make_farmer,  # the v4 opponent that wins on multiplier
    # The live bot with one number changed, for A/Bs -- see training/tuning.py.
    "shallow": with_budget(0.12),  # the budget as v8 found it
    "patient": with_budget(0.5),
    "pickups-half": with_pickup_weight(0.69),
    "pickups-double": with_pickup_weight(2.75),
    "sharp-race": with_softness(0.7),  # the race as v7 read it
    "lookahead-10": with_early_credit(0.10),
    "lookahead-25": with_early_credit(0.25),
    "pacifist": with_shot_margin(10**9),  # never shoots, the control for v9
    "decay-flat": with_decay(0.95),
}


@dataclass
class SnakeGame:
    """One game in progress: both bodies (head first), the food, the
    scores, and how many moves are left across both players."""

    rng: random.Random
    rows: int = 0  # 0 means "deal one", see __post_init__
    cols: int = 0
    bodies: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    scores: dict[str, int] = field(default_factory=lambda: {"A": 0, "B": 0})
    food: dict[tuple[int, int], int] = field(default_factory=dict)
    pickups: set[tuple[int, int]] = field(default_factory=set)
    walls: set[tuple[int, int]] = field(default_factory=set)
    # Shed tails (v7), mapped to the side allowed to eat each cell --
    # which is never the side that dropped it (`game.crash`).
    tail_food: dict[tuple[int, int], str] = field(default_factory=dict)
    # How often each side has crashed: the first one costs a whole score.
    crashes: dict[str, int] = field(default_factory=lambda: {"A": 0, "B": 0})
    # Proximity bombs (v8), mapped to their marker -- which says how far
    # each one reaches. Emptied for good once the clock passes the
    # bomb-free mark (`game.bombs.still_armed`).
    bombs: dict[tuple[int, int], str] = field(default_factory=dict)
    # Digits taken. Length stopped being a proxy for this under v7: tail
    # food grows a snake without being a digit, and a crash shortens one.
    bites: dict[str, int] = field(default_factory=lambda: {"A": 0, "B": 0})
    # `*` shot food (v9) and how many shots each side has fired.
    shot_food: set[tuple[int, int]] = field(default_factory=set)
    shots: dict[str, int] = field(default_factory=lambda: {"A": 0, "B": 0})
    # Stars and the turns of invincibility each side has left (v10).
    stars: set[Cell] = field(default_factory=set)
    invincible: dict[str, int] = field(default_factory=lambda: {"A": 0, "B": 0})
    # Rounds until the next single star is due, once one has been eaten.
    _star_due: int = FIRST_STAR_ROUND
    # Both sides move before the wall shrinks, so the shrink is owed once
    # per round rather than once per move.
    _moved_this_round: int = 0
    multipliers: dict[str, int] = field(
        default_factory=lambda: {"A": FIRST_MULTIPLIER, "B": FIRST_MULTIPLIER}
    )
    wanted: int = FIRST_WANTED  # shared by both snakes
    remaining: int = TOTAL_MOVES
    dead: str | None = None

    # What `training.cube_arena` deals differently. Not annotated, so the
    # dataclass leaves them alone.
    COPIES = (MIN_COPIES, MAX_COPIES)
    PICKUPS = PICKUPS_ON_BOARD
    BOMBS = ((BIG_BOMB, BIG_BOMBS), (SMALL_BOMB, SMALL_BOMBS))
    STARS_IN_FRENZY = FRENZY_STARS

    def __post_init__(self) -> None:
        self.rows = self.rows or self.rng.randint(MIN_SIDE, MAX_SIDE)
        self.cols = self.cols or self.rng.randint(MIN_SIDE, MAX_SIDE)
        self.bodies = _starting_bodies(self.rows, self.cols)
        self._deal()

    def _deal(self) -> None:
        """Everything that is on the board before the first move."""
        for offset in range(FOOD_ON_BOARD):
            self._place_copies(following_n(FIRST_WANTED, offset))
        for _ in range(self.PICKUPS):
            self._place_pickup()
        self._place_wall()
        self._deal_bombs()

    def _deal_bombs(self) -> None:
        """Two big and five small, as v8 deals them."""
        for marker, count in self.BOMBS:
            for _ in range(count):
                self._place_bomb(marker)

    @property
    def board_size(self) -> str:
        """As the server states it in `your_turn`: rows by columns."""
        return f"{self.rows}x{self.cols}"

    @property
    def occupied(self) -> set[tuple[int, int]]:
        return set(self.bodies["A"]) | set(self.bodies["B"])

    def length(self, side: str) -> int:
        return len(self.bodies[side])

    def render(self) -> str:
        """The board exactly as `your_turn` sends it, borders included."""
        grid = [[" "] * self.cols for _ in range(self.rows)]
        self._draw_prizes(grid)
        for side in SIDES:
            self._draw_snake(grid, side)
        return "\n".join("|" + "".join(row) + "|" for row in grid) + "\n"

    def _draw_prizes(self, grid: list[list[str]]) -> None:
        """The digits and the multiplier pickups, before the snakes go on
        top of them -- a snake never shares a cell with either."""
        for (row, col), marker in self._prizes().items():
            grid[row][col] = marker

    def _prizes(self) -> dict[tuple[int, int], str]:
        """Every non-snake marker on the board, by cell."""
        layers = (
            {cell: str(digit) for cell, digit in self.food.items()},
            dict.fromkeys(self.pickups, PICKUP_MARKER),
            dict.fromkeys(self.walls, WALL_MARKER),
            {cell: TAIL_FOOD[owner] for cell, owner in self.tail_food.items()},
            dict.fromkeys(self.shot_food, SHOT_FOOD_MARKER),
            dict.fromkeys(self.stars, STAR_MARKER),
            self.bombs,
        )
        drawn: dict[Cell, str] = {}
        for layer in layers:
            drawn.update(layer)
        return drawn

    def state_for(self, side: str) -> TurnState:
        return TurnState.from_event_data(
            {
                "game_id": "arena",
                "turn_token": "arena",
                "side": side,
                "score_1": self.scores["A"],
                "score_2": self.scores["B"],
                "remaining_moves": self.remaining,
                "multiplier_1": self.multipliers["A"],
                "multiplier_2": self.multipliers["B"],
                "invincible_1": self.invincible["A"],
                "invincible_2": self.invincible["B"],
                **self._board_fields(side),
            }
        )

    def _board_fields(self, side: str) -> dict:
        """The part of the payload that draws the board for `side`."""
        return {"board": self.render(), "board_size": self.board_size}

    # The geometry, so a board with one more axis can swap it.

    def _step(self, cell: Cell, direction: Direction) -> Cell:
        return step(cell, direction)

    def _blast_zone(self) -> frozenset[Cell]:
        return blast_zone(self.bombs)

    def _triggered(self, head: Cell) -> frozenset[Cell]:
        return triggered(self.bombs, head)

    def _shrink_wall(self) -> None:
        self.walls = set(shrunk(frozenset(self.walls)))

    def _shot_at(self, side: str, direction: Direction) -> Cell | None:
        """The first cell of the other snake a shot would reach."""
        return hit_cell(
            Board.parse(self.render()),
            self.bodies[side][0],
            direction,
            frozenset(self.walls),
            frozenset(self.bodies[_OTHER[side]]),
        )

    def play(self, side: str, play: Play) -> None:
        """A whole turn: a move, or a shot along the same direction."""
        self.invincible[side] = after_a_turn(self.invincible[side])
        if play.shoot:
            self._shoot(side, play.direction)
            self._round_passed()
            return
        self.apply(side, play.direction)

    def _shoot(self, side: str, direction: Direction) -> None:
        """v9: the snake stays put and pays `SHOT_COST`, hit or miss.

        Below the cost the shot does not fire at all and the turn is a
        rejected action; above it, whatever the shot reaches is cut from
        there to the tail and becomes `*` either snake may eat. The one
        shot at loses no points -- it is not a crash (`game.shooting`).
        """
        if not can_shoot(self.scores[side]):
            self.scores[side] += INVALID_ACTION
            return
        self.scores[side] -= SHOT_COST
        self.shots[side] += 1
        hit = self._shot_at(side, direction)
        if hit is not None and cuts(is_invincible(self.invincible[_OTHER[side]])):
            self._cut(_OTHER[side], hit)

    def _cut(self, side: str, hit: Cell) -> None:
        """Take `side` apart from `hit` back, leaving `*` behind -- except
        the cells inside a blast zone, which never become food at all."""
        cut = set(severed(tuple(self.bodies[side]), hit))
        self.bodies[side] = [c for c in self.bodies[side] if c not in cut]
        self.shot_food.update(cut - self._blast_zone())

    def apply(self, side: str, direction: Direction) -> None:
        """Move `side` one step, or crash it if that step is illegal."""
        body = self.bodies[side]
        head = self._step(body[0], direction)
        if self._crashes(head):
            if is_invincible(self.invincible[side]):
                self._free_crash(side, head)
            else:
                self._crash(side)
        else:
            self._advance(side, body, head)
            self._check_bombs(side)
        self._round_passed()

    def _check_bombs(self, side: str) -> None:
        """Set off every bomb the head now sits inside the reach of.

        Charged once however many went off, and the move itself stands:
        v8 is explicit that an explosion neither stops the snake nor
        sheds its tail, and is not a crash (`game.bombs`). Each bomb that
        fired is replaced by one of the same size somewhere out of reach
        of either head.
        """
        gone = self._triggered(self.bodies[side][0])
        if not gone:
            return
        if not is_invincible(self.invincible[side]):
            self.scores[side] = score_after_blast(self.scores[side])
        for cell in gone:
            marker = self.bombs.pop(cell)
            self._place_bomb(marker)

    def _free_crash(self, side: str, head: Cell) -> None:
        """A crash with a star in us: we stay put and pay nothing.

        Except against the rival, where staying put is the *point* --
        running into them cuts them exactly as a shot would, for free,
        and it is the only thing that cuts a rival who is invincible too
        (`game.star`).
        """
        other = _OTHER[side]
        if head in self.bodies[other]:
            self._cut(other, head)

    def _crash(self, side: str) -> None:
        """v7: the snake stays put, sheds everything past its third cell
        as food for the other one, and pays with its score -- all of it
        the first time, 500 after that. Nothing is paid to the opponent
        and the match carries on (`game.crash`)."""
        body = self.bodies[side]
        for cell in shed(tuple(body)):
            self.tail_food[cell] = _OTHER[side]
        self.bodies[side] = list(kept(tuple(body)))
        self.scores[side] = score_after_crash(
            self.scores[side], first=self.crashes[side] == 0
        )
        self.crashes[side] += 1
        if is_lost(self.scores[side]):
            self.dead = side

    def _round_passed(self) -> None:
        """The wall shrinks once both players have had their move."""
        self._moved_this_round += 1
        if self._moved_this_round < len(SIDES):
            return
        self._moved_this_round = 0
        self._shrink_wall()
        if not self.walls:
            self._place_wall()
        if not still_armed(self.remaining):
            self.bombs.clear()  # v8: the end of the match is bomb-free
        self._restock_stars()

    def _restock_stars(self) -> None:
        """Keep the board's stars to schedule (`game.star`).

        One at a time, the first after `FIRST_STAR_ROUND` rounds and the
        next `RESPAWN_ROUNDS` after an invincibility runs out -- and
        none at all while a snake is still invincible. Then the frenzy:
        from `FRENZY_FROM` moves left, ten at once, each replaced the
        moment it is eaten.
        """
        if in_frenzy(self.remaining):
            self._fill_frenzy()
        elif any(is_invincible(turns) for turns in self.invincible.values()):
            self.stars.clear()
            self._star_due = RESPAWN_ROUNDS
        elif not self.stars:
            self._count_down_to_a_star()

    def _fill_frenzy(self) -> None:
        """Ten at a time, each replaced as soon as it is eaten."""
        while len(self.stars) < self.STARS_IN_FRENZY and self._place_star(anywhere=True):
            pass

    def _count_down_to_a_star(self) -> None:
        self._star_due -= 1
        if self._star_due <= 0:
            self._place_star()

    def _place_star(self, anywhere: bool = False) -> bool:
        """Drop a star, equidistant from both heads unless the frenzy has
        started -- then anywhere free. Never inside a blast zone."""
        choices = self._star_cells(anywhere)
        if not choices:
            return False
        self.stars.add(self.rng.choice(choices))
        return True

    def _star_cells(self, anywhere: bool) -> list[Cell]:
        """Where a star may go: free, out of every blast zone, and -- for
        a single star -- the same distance from both heads."""
        unsafe = self._blast_zone()
        free = [cell for cell in self._free_cells() if cell not in unsafe]
        if anywhere:
            return free
        return fair_cells(free, (self.bodies["A"][0], self.bodies["B"][0]))

    def _crashes(self, head: tuple[int, int]) -> bool:
        """Off the board, into a body, or into the `#`. Since v7 the wall
        is one of the four rather than a case of its own."""
        row, col = head
        return (
            not (0 <= row < self.rows and 0 <= col < self.cols)
            or head in self.occupied
            or head in self.walls
        )

    def _advance(self, side: str, body: list[tuple[int, int]], head: tuple[int, int]) -> None:
        if self._take_prize(side, body, head):
            return
        eaten = self.food.get(head)
        self.bodies[side] = [head] + (body[:-1] if eaten is None else body)
        if eaten is None:
            self.scores[side] += TURN_POINTS
            return
        self.scores[side] += self._digit_worth(side, eaten)
        del self.food[head]
        self._restock(side, eaten)

    def _digit_worth(self, side: str, eaten: int) -> int:
        """What a digit pays. A wrong one is free while a star is in us:
        it still reappears elsewhere and still grows us, it just does not
        cost the 500 (`game.star`)."""
        if eaten != self.wanted and is_invincible(self.invincible[side]):
            return 0
        return score_for(eaten, self.wanted, self.multipliers[side])

    def _take_prize(self, side: str, body: list[Cell], head: Cell) -> bool:
        """A step onto a pickup or a star, or False for neither."""
        if head in self.pickups:
            # Flat points, one more step of multiplier, and no growth: a
            # pickup is not food. A replacement turns up the same turn.
            self.bodies[side] = [head] + body[:-1]
            self.scores[side] += MULTIPLIER_POINTS
            self.multipliers[side] = after_pickup(self.multipliers[side])
            self.pickups.discard(head)
            self._place_pickup()
            return True
        if head in self.stars:
            self._take_star(side, body, head)
            return True
        return self._take_scraps(side, body, head)

    def _restock(self, side: str, eaten: int) -> None:
        """What the board does once `eaten` has been taken off it."""
        if eaten != self.wanted:
            self._place(eaten)  # the same value goes back somewhere else
            return
        self.bites[side] += 1
        # v6: every other copy of the digit goes with the one bitten, and
        # the digit five places ahead turns up in copies of its own. The
        # run slides on for both of us.
        self.food = {cell: d for cell, d in self.food.items() if d != eaten}
        self.wanted = after_eating(eaten, self.wanted)
        self._place_copies(following_n(self.wanted, FOOD_ON_BOARD - 1))

    def _take_star(self, side: str, body: list[Cell], head: Cell) -> None:
        """Feeds like any loose food and restarts the fifty turns."""
        self.stars.discard(head)
        self.bodies[side] = [head] + body
        self.scores[side] += STAR_POINTS * self.multipliers[side]
        self.invincible[side] = star_restart(self.invincible[side])

    def _take_scraps(
        self, side: str, body: list[Cell], head: Cell
    ) -> bool:
        """A step onto what some snake left behind, or False if the cell
        holds none of it. `*` is open to either side; a shed tail only to
        the one whose letter it carries."""
        if head in self.shot_food:
            self.shot_food.discard(head)
            self.bodies[side] = [head] + body
            self.scores[side] += SHOT_FOOD_POINTS * self.multipliers[side]
            return True
        if head in self.tail_food:
            self._take_tail_food(side, body, head)
            return True
        return False

    def _take_tail_food(
        self, side: str, body: list[tuple[int, int]], head: tuple[int, int]
    ) -> None:
        """A step onto a shed tail. Whose letter is on it decides
        everything: ours to eat pays 100 at our multiplier and grows us,
        and our own only wipes off the board -- which is the one way to
        deny it to them (`game.crash`)."""
        ours = self.tail_food.pop(head) == side
        self.bodies[side] = [head] + (body if ours else body[:-1])
        self.scores[side] += (
            TAIL_FOOD_POINTS * self.multipliers[side] if ours else TURN_POINTS
        )

    def _draw_snake(self, grid: list[list[str]], side: str) -> None:
        head_marker, body_marker = markers(side, is_invincible(self.invincible[side]))
        for row, col in self.bodies[side][1:]:
            grid[row][col] = body_marker
        head_row, head_col = self.bodies[side][0]
        grid[head_row][head_col] = head_marker

    def _place_copies(self, digit: int) -> None:
        """Drop `digit` on the board in v6's three-to-five copies, so no
        one can camp the only one."""
        for _ in range(self.rng.randint(*self.COPIES)):
            self._place(digit)

    def _place(self, digit: int) -> None:
        """Drop `digit` on a free cell outside every blast zone."""
        free = self._edible_cells()
        if free:
            self.food[self.rng.choice(free)] = digit

    def _place_pickup(self) -> None:
        """Drop a multiplier pickup on a free cell outside every zone."""
        free = self._edible_cells()
        if free:
            self.pickups.add(self.rng.choice(free))

    def _edible_cells(self) -> list[tuple[int, int]]:
        """Free cells where something edible may go. v8 is explicit that
        nothing edible is ever within reach of a bomb, which is what
        makes the zones free to avoid: there is never a reason to be in
        one."""
        unsafe = self._blast_zone()
        return [cell for cell in self._free_cells() if cell not in unsafe]

    def _place_bomb(self, marker: str) -> None:
        """Drop a bomb where it threatens nobody yet and nothing edible.

        The rule is strict about both halves: a new bomb is never within
        reach of either head, and nothing edible is ever inside a blast
        zone -- so a bomb may not be dropped where its own zone would
        cover food or an `X` either. Gives up rather than loop if the
        board has no such cell, which a crowded one may not.
        """
        reach = blast_zone({(0, 0): marker})
        edible = set(self.food) | self.pickups
        heads = {self.bodies[side][0] for side in SIDES}
        keep_clear = edible | heads
        free = self._free_cells()
        for cell in self.rng.sample(free, k=len(free)):
            covered = {(cell[0] + dr, cell[1] + dc) for dr, dc in reach}
            if not covered & keep_clear:
                self.bombs[cell] = marker
                return

    def _place_wall(self) -> None:
        """A straight run of odd length up to `MAX_WALL` on empty cells.

        Tries a few times and gives up rather than loop: on a crowded
        board there may be no room for a run of any length, and a turn
        without a wall is a fair reading of that.
        """
        free = set(self._free_cells())
        for _ in range(20):
            length = self.rng.randrange(1, MAX_WALL + 1, 2)
            vertical = self.rng.random() < 0.5
            row = self.rng.randrange(self.rows)
            col = self.rng.randrange(self.cols)
            cells = {
                (row + i, col) if vertical else (row, col + i)
                for i in range(length)
            }
            if cells <= free:
                self.walls = cells
                return

    def _free_cells(self) -> list[tuple[int, int]]:
        taken = (
            self.occupied
            | set(self.food)
            | self.pickups
            | self.walls
            | set(self.tail_food)
            | self.shot_food
            | self.stars
            | set(self.bombs)
        )
        return [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if (r, c) not in taken
        ]


def _starting_bodies(rows: int, cols: int) -> dict[str, list[tuple[int, int]]]:
    """Both snakes three cells long, facing each other across the board."""
    return {
        "A": [(1, 2), (1, 1), (1, 0)],
        "B": [(rows - 2, cols - 3), (rows - 2, cols - 2), (rows - 2, cols - 1)],
    }


@dataclass(frozen=True)
class GameResult:
    winner: str  # "A", "B" or "tie"
    scores: dict[str, int]
    food: dict[str, int]
    pickups: dict[str, int]  # `X` taken, which is the multiplier less one
    dead: str | None


def play(strategies: dict[str, Strategy], seed: int) -> GameResult:
    """Play one full game. `strategies` maps "A"/"B" to the strategy
    controlling that side."""
    return play_out(SnakeGame(rng=random.Random(seed)), strategies)


def play_out(game: SnakeGame, strategies: dict[str, Strategy]) -> GameResult:
    """Play a game that has already been dealt to its end."""
    side = "A"
    while game.remaining > 0 and game.dead is None:
        game.play(side, strategies[side].choose_play(game.state_for(side)))
        game.remaining -= 1
        side = _OTHER[side]
    return _result(game)


def _result(game: SnakeGame) -> GameResult:
    scores = _final_scores(game)
    food = dict(game.bites)
    pickups = {side: game.multipliers[side] - FIRST_MULTIPLIER for side in SIDES}
    return GameResult(
        winner=_winner(scores), scores=scores, food=food, pickups=pickups, dead=game.dead
    )


def _final_scores(game: SnakeGame) -> dict[str, int]:
    """The scoreboard as it stands.

    Nothing is added here any more. Crashes are paid for as they happen
    (`SnakeGame._crash`), and v7 removed the two numbers this used to
    apply: the dead snake's extra 500 and the survivor's 1000. `game.dead`
    now means only that a side fell past `game.crash.LOSS_FLOOR`, and the
    loss is already in its score.
    """
    return dict(game.scores)


def _winner(scores: dict[str, int]) -> str:
    if scores["A"] == scores["B"]:
        return "tie"
    return "A" if scores["A"] > scores["B"] else "B"


@dataclass
class MatchResult:
    """Totals over a run of games, from the first strategy's point of view."""

    games: int = 0
    wins: int = 0
    losses: int = 0
    ties: int = 0
    deaths: int = 0
    opponent_deaths: int = 0
    food: int = 0
    opponent_food: int = 0
    pickups: int = 0
    opponent_pickups: int = 0
    score: int = 0
    opponent_score: int = 0

    @property
    def win_rate(self) -> float:
        """Ties count as half a win, as they do in any points table."""
        return (self.wins + 0.5 * self.ties) / self.games if self.games else 0.0

    @property
    def margin(self) -> float:
        """Average points ahead (or behind) per game -- far less noisy
        than the win rate, so prefer it when comparing two close runs."""
        return (self.score - self.opponent_score) / self.games if self.games else 0.0

    def __str__(self) -> str:
        return (
            f"{self.win_rate:6.1%}  {self.wins}W-{self.losses}L-{self.ties}T  "
            f"margin {self.margin:+7.0f}  "
            f"food {self.food / self.games:.1f} vs {self.opponent_food / self.games:.1f}  "
            f"X {self.pickups / self.games:.1f} vs {self.opponent_pickups / self.games:.1f}  "
            f"deaths {self.deaths}/{self.opponent_deaths}"
        )


def run_match(make_a, make_b, games: int = 100, seed: int = 1000, play_game=play) -> MatchResult:
    """Play `games` games between the two strategies, swapping sides every
    other game so neither one keeps A's first-move advantage."""
    result = MatchResult(games=games)
    for index in range(games):
        swapped = index % 2 == 1
        our_side = "B" if swapped else "A"
        strategies = _seat(make_a(), make_b(), our_side)
        _record(result, play_game(strategies, seed + index), our_side)
    return result


def _seat(ours: Strategy, theirs: Strategy, our_side: str) -> dict[str, Strategy]:
    return {our_side: ours, _OTHER[our_side]: theirs}


def _record(result: MatchResult, game: GameResult, our_side: str) -> None:
    their_side = _OTHER[our_side]
    _record_outcome(result, game.winner, our_side, their_side)
    result.deaths += game.dead == our_side
    result.opponent_deaths += game.dead == their_side
    result.food += game.food[our_side]
    result.opponent_food += game.food[their_side]
    result.pickups += game.pickups[our_side]
    result.opponent_pickups += game.pickups[their_side]
    result.score += game.scores[our_side]
    result.opponent_score += game.scores[their_side]


def _record_outcome(result: MatchResult, winner: str, our_side: str, their_side: str) -> None:
    if winner == our_side:
        result.wins += 1
    elif winner == their_side:
        result.losses += 1
    else:
        result.ties += 1


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", choices=sorted(STRATEGIES), nargs="?", default="tactical")
    parser.add_argument("second", choices=sorted(STRATEGIES), nargs="?", default="greedy")
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1000)
    parser.add_argument(
        "--fixed-depth",
        action="store_true",
        help="play the base search only, so a seed is a fixed game "
             "(see game.search.FIXED_DEPTH) -- use this for any A/B",
    )
    args = parser.parse_args(argv)

    if args.fixed_depth:
        search.FIXED_DEPTH = True
    result = run_match(
        STRATEGIES[args.first], STRATEGIES[args.second], games=args.games, seed=args.seed
    )
    print(f"{args.first} vs {args.second}: {result}")


if __name__ == "__main__":  # pragma: no cover
    main()

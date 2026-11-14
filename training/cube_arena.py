"""The arena for the v11 cube: `training.arena` with one more axis.

Everything about scores, crashes, stars and the digit cycle is inherited.
What changes is the geometry, how much is dealt, and above all that each
side is sent only its own three planes, as the server does.

    python -m training.cube_arena cube amnesiac --games 20
    python -m training.cube_arena cube all --games 20 --jobs 4
"""
from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from multiprocessing import Pool

from bot.cube_strategy import CubeStrategy, CubeWeights
from bot.strategy import GreedyStrategy, Strategy
from game.bombs import BIG_BOMB, REACH, SMALL_BOMB
from game.cube import PLANES, Cell, CubeDirection, around, blast_zone, chebyshev, in_bounds, manhattan, step
from game.snake import markers
from game.star import is_invincible
from training.arena import SIDES, _OTHER, GameResult, MatchResult, SnakeGame, play_out, run_match
from training.cube_rivals import Gunner, Hunter, Stargazer

SIDE = 20
START_LEVEL = 10
PLATE_REACH = (1, 2, 3, 4, 5)  # half of an odd side, 3 to 11
EMPTY = " "
ALL = "all"  # in place of a rival: one match against each


def _with(**changes):
    return lambda: CubeStrategy(CubeWeights(**changes))


STRATEGIES = {
    "cube": CubeStrategy,
    # Controls: the same player with one thing changed.
    "amnesiac": _with(remember=False),
    "explorer": _with(explore=0.10),  # goes out of its way to see new planes
    "one-stop": _with(links=1),
    # The flat bot, which only ever sees and uses its own level.
    "flat": GreedyStrategy,
    # Players with other ideas, see `training.cube_rivals`.
    "hunter": Hunter,
    "gunner": Gunner,
    "stargazer": Stargazer,
}


@dataclass
class CubeGame(SnakeGame):
    """One v11 game. Cells are `(level, row, col)`."""

    levels: int = SIDE
    _plate: tuple[int, Cell, int] | None = None  # (axis, centre, reach)

    COPIES = (10, 15)
    PICKUPS = 6
    BOMBS = ((BIG_BOMB, 6), (SMALL_BOMB, 15))
    STARS_IN_FRENZY = 30

    def __post_init__(self) -> None:
        self.rows = self.rows or SIDE
        self.cols = self.cols or SIDE
        level = min(START_LEVEL, self.levels - 1)
        self.bodies = {
            "A": [(level, 1, col) for col in (2, 1, 0)],
            "B": [(level, self.rows - 2, self.cols - back) for back in (3, 2, 1)],
        }
        self._deal()

    @property
    def size(self) -> Cell:
        return self.levels, self.rows, self.cols

    @property
    def board_size(self) -> str:
        return "x".join(str(side) for side in self.size)

    # -- what a side is shown ------------------------------------------

    def _board_fields(self, side: str) -> dict:
        head = self.bodies[side][0]
        drawn = self._drawn()
        level, row, col = head
        planes = {
            "board_x": _drawing(drawn, self.levels, self.rows, lambda i, j: (i, j, col)),
            "board_y": _drawing(drawn, self.levels, self.cols, lambda i, j: (i, row, j)),
            "board_z": _drawing(drawn, self.rows, self.cols, lambda i, j: (level, i, j)),
        }
        return {
            **planes,
            "board": "\n".join(planes[name] for name in PLANES),
            "board_size": self.board_size,
            "levels": self.levels,
            "rows": self.rows,
            "cols": self.cols,
            "head": {"level": level, "row": row, "col": col},
        }

    def _drawn(self) -> dict[Cell, str]:
        drawn = self._prizes()
        for side in SIDES:
            head_marker, body_marker = markers(side, is_invincible(self.invincible[side]))
            drawn.update(dict.fromkeys(self.bodies[side], body_marker))
            drawn[self.bodies[side][0]] = head_marker
        return drawn

    # -- geometry ------------------------------------------------------

    def _step(self, cell: Cell, direction) -> Cell:
        return step(cell, CubeDirection(direction.value))

    def _blast_zone(self) -> set[Cell]:
        return blast_zone(self.bombs)

    def _triggered(self, head: Cell) -> frozenset[Cell]:
        return frozenset(
            cell for cell, marker in self.bombs.items() if chebyshev(cell, head) <= REACH[marker]
        )

    def _shot_at(self, side: str, direction) -> Cell | None:
        cell = self._step(self.bodies[side][0], direction)
        while in_bounds(cell, self.size) and cell not in self.walls:
            if cell in self.bodies[_OTHER[side]]:
                return cell
            cell = self._step(cell, direction)
        return None

    def _crashes(self, head: Cell) -> bool:
        return not in_bounds(head, self.size) or head in self.occupied or head in self.walls

    def _free_cells(self) -> list[Cell]:
        taken = self.occupied | self.walls | set(self._prizes())
        return [
            (level, row, col)
            for level in range(self.levels)
            for row in range(self.rows)
            for col in range(self.cols)
            if (level, row, col) not in taken
        ]

    # -- placing things ------------------------------------------------

    def _place_bomb(self, marker: str) -> None:
        """Out of reach of both heads and of everything edible."""
        edible = set(self._prizes()) - set(self.bombs) - self.walls
        keep_clear = edible | {self.bodies[side][0] for side in SIDES}
        free = self._free_cells()
        self.rng.shuffle(free)
        clear = (cell for cell in free if keep_clear.isdisjoint(around(cell, REACH[marker])))
        cell = next(clear, None)
        if cell is not None:
            self.bombs[cell] = marker

    def _place_wall(self) -> None:
        """A square plate across one of the three axes, on free cells."""
        free = set(self._free_cells())
        for _ in range(20):
            centre = tuple(self.rng.randrange(side) for side in self.size)
            plate = (self.rng.randrange(3), centre, self.rng.choice(PLATE_REACH))
            if _plate_cells(plate) <= free:
                self._plate, self.walls = plate, _plate_cells(plate)
                return

    def _shrink_wall(self) -> None:
        """One ring less every round, and gone after the last cell."""
        if self._plate is None:
            return
        axis, centre, reach = self._plate
        self._plate = (axis, centre, reach - 1) if reach else None
        self.walls = _plate_cells(self._plate) if self._plate else set()

    def _star_cells(self, anywhere: bool) -> list[Cell]:
        unsafe = self._blast_zone()
        free = [cell for cell in self._free_cells() if cell not in unsafe]
        if anywhere:
            return free
        return _fair_and_visible(free, self.bodies["A"][0], self.bodies["B"][0])


def _drawing(drawn: dict[Cell, str], height: int, width: int, place) -> str:
    """One plane as text. `place` turns a line and a character into a cell."""
    lines = ("".join(drawn.get(place(i, j), EMPTY) for j in range(width)) for i in range(height))
    return "".join(f"|{line}|\n" for line in lines)


def _plate_cells(plate: tuple[int, Cell, int]) -> set[Cell]:
    axis, centre, reach = plate
    return {cell for cell in around(centre, reach) if cell[axis] == centre[axis]}


def _fair_and_visible(free: list[Cell], a: Cell, b: Cell) -> list[Cell]:
    """The nearest cells at the same distance from both heads that both
    snakes can see."""
    away = {cell: manhattan(cell, a) for cell in free if _fair(cell, a, b)}
    nearest = min(away.values(), default=0)
    return [cell for cell, distance in away.items() if distance == nearest]


def _fair(cell: Cell, a: Cell, b: Cell) -> bool:
    return manhattan(cell, a) == manhattan(cell, b) and _in_view(cell, a) and _in_view(cell, b)


def _in_view(cell: Cell, head: Cell) -> bool:
    return any(place == ours for place, ours in zip(cell, head))


def play(strategies: dict[str, Strategy], seed: int) -> GameResult:
    return play_out(CubeGame(rng=random.Random(seed)), strategies)


def run_cube_match(first: str, second: str, games: int, seed: int) -> MatchResult:
    return run_match(STRATEGIES[first], STRATEGIES[second], games=games, seed=seed, play_game=play)


def _pair(match: tuple[str, str, int, int]) -> MatchResult:
    return run_cube_match(*match)


def run_split(first: str, second: str, games: int, seed: int, run=map) -> MatchResult:
    """The same match as `run_cube_match`, cut into pairs of games -- one
    from each side of the board -- that `run` may play in parallel."""
    pairs = [(first, second, min(2, games - done), seed + done) for done in range(0, games, 2)]
    total = MatchResult()
    for result in run(_pair, pairs):
        for name, value in vars(result).items():
            setattr(total, name, getattr(total, name) + value)
    return total


def _opponents(first: str, second: str) -> list[str]:
    return [name for name in STRATEGIES if name != first] if second == ALL else [second]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", choices=sorted(STRATEGIES), nargs="?", default="cube")
    parser.add_argument("second", choices=[ALL, *sorted(STRATEGIES)], nargs="?", default="amnesiac")
    parser.add_argument("--games", type=int, default=20)
    parser.add_argument("--seed", type=int, default=1000)
    parser.add_argument("--jobs", type=int, default=1, help="how many games to play at once")
    args = parser.parse_args(argv)
    with Pool(args.jobs) as pool:
        for second in _opponents(args.first, args.second):
            result = run_split(args.first, second, args.games, args.seed, run=pool.imap)
            print(f"{args.first} vs {second}: {result}", flush=True)


if __name__ == "__main__":  # pragma: no cover
    main()

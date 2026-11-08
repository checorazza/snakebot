"""What we know about the cube beyond this turn's three planes.

Under v11 a turn shows about one cell in seven. The rest has to be
remembered, and it is worth remembering: digits, pickups and bombs stay
put until somebody takes them or sets them off. Three things need more
care than "last thing seen there":

* **Our own body.** The planes show only the parts of it in line with
  the head, so it is followed move by move instead, and corrected
  whenever a cell that should be ours is in view and is not.
* **The wanted digit.** On a flat board it could be read off the window
  of five. Three planes rarely show all five, so it is tracked: our own
  bites, the rival's score jumps, and any visible digit that does not fit
  the window we believed in.
* **Walls and the rival.** Both move, so old sightings expire.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from game.board import FOOD_MARKERS, MULTIPLIER_MARKER, SHOT_FOOD_MARKER, STAR_MARKER, TAIL_FOOD, WALL_MARKER
from game.bombs import BOMB_MARKERS, REACH, still_armed
from game.crash import KEPT_CELLS
from game.cube import Cell, CubeView, around, blast_zone, chebyshev, manhattan
from game.sequence import CORRECT_DIGIT_POINTS, DIGITS, FIRST_WANTED, following, window_order
from game.snake import markers

# How many of our turns a sighting stays believable. A plate loses a ring
# a round and is gone in six at most; a snake keeps moving.
WALL_MEMORY = 3
RIVAL_MEMORY = 6

_OTHER_SIDE = {"A": "B", "B": "A"}
_LASTING = frozenset(
    (*FOOD_MARKERS, MULTIPLIER_MARKER, SHOT_FOOD_MARKER, STAR_MARKER, *TAIL_FOOD.values(), *BOMB_MARKERS)
)
_NEVER_NEAR_A_BOMB = _LASTING - frozenset(BOMB_MARKERS)


@dataclass
class CubeMemory:
    """One match as seen from one side."""

    side: str
    size: Cell = (0, 0, 0)
    turn: int = 0
    head: Cell = (0, 0, 0)
    body: list[Cell] = field(default_factory=list)  # head first
    strays: set[Cell] = field(default_factory=set)  # ours in view, but not where we thought
    items: dict[Cell, str] = field(default_factory=dict)
    seen: set[Cell] = field(default_factory=set)
    walls: dict[Cell, int] = field(default_factory=dict)
    rival: dict[Cell, int] = field(default_factory=dict)
    rival_head: Cell | None = None
    rival_head_turn: int = 0
    wanted: int = FIRST_WANTED
    crashes: int = 0
    # Set by whoever decides: a shot also leaves the head where it was,
    # and so does bumping into something while invincible.
    stood_still_on_purpose: bool = False
    _their_score: int = 0
    _their_multiplier: int = 1

    def observe(self, state) -> None:
        """Bring the memory up to date with a `TurnState` that has a cube."""
        view = state.cube
        self.turn += 1
        self.size = view.size
        eaten = self.items.get(view.head)
        self._follow_body(view, eaten, _own_markers(self.side, state.invincible))
        self._follow_digits(view, eaten, state)
        self._absorb(view, state)
        self._their_score, self._their_multiplier = state.their_score, state.their_multiplier

    # -- our own body --------------------------------------------------

    def _follow_body(self, view: CubeView, eaten: str | None, ours: frozenset[str]) -> None:
        visible = {cell for cell, marker in view.cells.items() if marker in ours}
        self.head = view.head
        self._advance_body(visible, eaten)
        self._correct_body(view, ours)
        self.strays = visible - set(self.body)
        self.stood_still_on_purpose = False

    def _advance_body(self, visible: set[Cell], eaten: str | None) -> None:
        if not self.body or manhattan(self.body[0], self.head) > 1:
            self.body = sorted(visible | {self.head}, key=lambda cell: manhattan(cell, self.head))
        elif self.body[0] == self.head:
            self._stood_still()
        else:
            self._moved(eaten)

    def _stood_still(self) -> None:
        if self.stood_still_on_purpose:
            return
        self.crashes += 1
        del self.body[KEPT_CELLS:]

    def _moved(self, eaten: str | None) -> None:
        self.body.insert(0, self.head)
        if not self._grows(eaten):
            self.body.pop()

    def _grows(self, eaten: str | None) -> bool:
        if eaten is None:
            return False
        return eaten in FOOD_MARKERS or eaten in (SHOT_FOOD_MARKER, STAR_MARKER, TAIL_FOOD[self.side])

    def _correct_body(self, view: CubeView, ours: frozenset[str]) -> None:
        """Cut the remembered body at the first cell that is in view and is
        not ours: a shot, or growth that did not happen."""
        for index, cell in enumerate(self.body):
            if cell in view.cells and view.cells[cell] not in ours:
                del self.body[index:]
                return

    # -- the digit cycle -----------------------------------------------

    def _follow_digits(self, view: CubeView, eaten: str | None, state) -> None:
        visible = _digits_in(view)
        if eaten == str(self.wanted):
            self.wanted = following(self.wanted)
        if self.wanted not in visible and self._rival_took_the_digit(state):
            self.wanted = following(self.wanted)
        self._fit_window(visible)
        self._drop_stale_digits()

    def _drop_stale_digits(self) -> None:
        """Forget digits outside the window: every copy is gone once one
        of them is eaten."""
        stale = set(FOOD_MARKERS) - {str(digit) for digit in window_order(self.wanted)}
        self.items = {cell: marker for cell, marker in self.items.items() if marker not in stale}

    def _rival_took_the_digit(self, state) -> bool:
        """Whether their score moved by exactly what the digit pays them."""
        worth = self.wanted * CORRECT_DIGIT_POINTS * self._their_multiplier
        return state.their_score - self._their_score in (worth, worth + 1)

    def _fit_window(self, visible: set[int]) -> None:
        """Slide the window forward until it explains every digit in view."""
        for _ in range(DIGITS):
            if visible <= set(window_order(self.wanted)):
                return
            self.wanted = following(self.wanted)

    # -- everything else -----------------------------------------------

    def _absorb(self, view: CubeView, state) -> None:
        theirs = markers(_OTHER_SIDE[self.side], state.their_invincible > 0)
        self.seen.update(view.cells)
        for cell, marker in view.cells.items():
            _keep(self.items, cell, marker, marker in _LASTING)
            _keep(self.walls, cell, self.turn, marker == WALL_MARKER)
            _keep(self.rival, cell, self.turn, marker in theirs)
            if marker == theirs[0]:
                self.rival_head, self.rival_head_turn = cell, self.turn
        self._expire()
        self._clear_bombs(state)

    def _expire(self) -> None:
        self.walls = {c: turn for c, turn in self.walls.items() if self.turn - turn < WALL_MEMORY}
        self.rival = {c: turn for c, turn in self.rival.items() if self.turn - turn < RIVAL_MEMORY}

    def _clear_bombs(self, state) -> None:
        """Forget the bombs that are gone: all of them late in the match,
        and before that any whose reach we are standing in."""
        armed = still_armed(state.remaining_moves or None)
        for cell, marker in self.bombs().items():
            if not armed or chebyshev(cell, self.head) <= REACH[marker]:
                del self.items[cell]

    # -- questions the strategy asks -----------------------------------

    def bombs(self) -> dict[Cell, str]:
        return {cell: marker for cell, marker in self.items.items() if marker in BOMB_MARKERS}

    def blast_zone(self) -> set[Cell]:
        return blast_zone(self.bombs())

    def bomb_free(self) -> tuple[set[Cell], set[Cell]]:
        """(cells with no big bomb, cells with no bomb of any size) as far
        as we can tell. A cell we have seen is known. So is the ground near
        anything edible, because the rules never put the two together."""
        prizes = [cell for cell, marker in self.items.items() if marker in _NEVER_NEAR_A_BOMB]
        no_big = self.seen.union(*(around(cell, 2) for cell in prizes))
        none = self.seen.union(*(around(cell, 1) for cell in prizes))
        return no_big, none

    def rival_near(self) -> tuple[Cell, int] | None:
        """(where their head was, how many turns ago), while that is recent
        enough to mean anything."""
        age = self.turn - self.rival_head_turn
        if self.rival_head is None or age >= RIVAL_MEMORY:
            return None
        return self.rival_head, age


def _own_markers(side: str, invincible: int) -> frozenset[str]:
    return frozenset(markers(side, invincible > 0))


def _digits_in(view: CubeView) -> set[int]:
    return {int(marker) for marker in view.cells.values() if marker in FOOD_MARKERS}


def _keep(store: dict, cell: Cell, value, wanted: bool) -> None:
    if wanted:
        store[cell] = value
    else:
        store.pop(cell, None)

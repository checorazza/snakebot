"""The one hard constraint every `Strategy` in `bot.strategy` and
`bot.tactics` must satisfy before applying any other preference: never
choose a move that dies on the very next step if another move doesn't --
and, since food became numbered, never bite a digit we aren't allowed to
eat if another move doesn't.
Kept as a discard, not a score -- a strategy can rank freely among
`safe_moves`, but must never let a strong preference outweigh a move this
excludes (see `bot.tactics`'s module docstring).

Previously each `Strategy` rebuilt the same "who's on the board, what's
blocked, which directions survive" setup independently, in three separate
places (`bot.strategy`, `bot.tactics`, `game.analysis`). This module is
now the single place that setup lives.

The wrong-digit filter belongs here, at the discard, rather than in any
one tactic, because only one tactic looks at food at all. The escape,
attack, survival and territory tiers of `bot.tactics` have never had a
reason to know food exists, and left to themselves they walk over a -500
digit for a cell of extra room -- 2.0 wrong bites a game against 2.3
right ones, in a 100-game arena run. Filtering the candidate list once,
here, makes every tactic decline the trap without any of them having to
learn what a digit is.
"""
from __future__ import annotations

from dataclasses import dataclass

from game.board import Board
from game.bombs import blast_zone, still_armed
from game.direction import Direction, step
from game.sequence import FIRST_MULTIPLIER, FIRST_WANTED
from game.snake import Snake, opponent_snake, own_snake
from game.star import is_invincible
from game.state import TurnState


@dataclass(frozen=True)
class SafetyContext:
    """Everything a per-turn safety/strategy decision starts from: our
    snake, the opponent's (`None` once they're gone), the union of cells
    a move can't step into, and the cells the opponent can take from us
    on their next move (`contested`)."""

    board: Board
    me: Snake
    opponent: Snake | None
    blocked: frozenset[tuple[int, int]]
    contested: frozenset[tuple[int, int]] = frozenset()
    # The `#` cells. They are part of `blocked` as well, because no snake
    # can ever stand on one -- this set is what tells the difference
    # between a cell that kills us and a cell that merely fines us.
    walls: frozenset[tuple[int, int]] = frozenset()
    wanted: int = FIRST_WANTED
    their_delay: int = 0  # see `TurnState.their_delay`
    moves_left: int | None = None  # see `TurnState.moves_left`
    multiplier: int = FIRST_MULTIPLIER  # see `TurnState.multiplier`
    their_multiplier: int = FIRST_MULTIPLIER
    # The scoreboard, and how often each side has crashed. Not about what
    # is safe in itself -- they are here because since v7 what a crash
    # costs depends on both (`game.crash`), and `game.search` has to
    # price one.
    my_score: int = 0
    their_score: int = 0
    crashed: int = 0  # see `TurnState.crashed`
    their_crashed: int = 0
    # Shed tails (v7). `tail_food` is what *we* may eat -- their crashes --
    # and `shed` is what we dropped, which only they may eat and which we
    # can clear by stepping on it. Neither blocks anything: every one of
    # these cells is walkable by both snakes.
    tail_food: frozenset[tuple[int, int]] = frozenset()
    shed: frozenset[tuple[int, int]] = frozenset()
    # Cells a head cannot end a move on without a bomb going off (v8).
    # Not blocked -- walking in is perfectly legal, it just costs the
    # whole score -- and empty once the bombs expire (`game.bombs`).
    blast: frozenset[tuple[int, int]] = frozenset()
    # Shot food (v9): `*` cells either snake may eat. Walkable, worth
    # points, and contested by both of us -- see `game.shooting`.
    shot_food: frozenset[tuple[int, int]] = frozenset()
    # Stars on the board, and the turns of invincibility each side has
    # left (v10). The counters are load-bearing twice over: they decide
    # which case the snakes are drawn in, and whether a crash costs
    # anything at all (`game.star`).
    stars: frozenset[tuple[int, int]] = frozenset()
    invincible: int = 0
    their_invincible: int = 0

    @property
    def lead(self) -> int:
        """Our score minus theirs."""
        return self.my_score - self.their_score

    @property
    def safe_moves(self) -> list[Direction]:
        """Directions that neither crash nor throw 500 points away. A
        multiplier pickup is never struck off: it is free points and a
        permanent raise, and neither is tail food we are allowed to eat.

        While a star is in us none of this costs points at all
        (`game.star`) -- a crash just leaves us standing and a wrong
        digit is free -- but the filters stay, because a move that does
        not move us is still a turn thrown away, and the turn is what
        these matches are short of. The one exception is carved out
        above: running into the opponent while invincible is not a
        crash to be avoided but a free cut, and `ramming_moves` names
        those separately rather than letting them hide in this list.

        Three costs, and they are not equal. A wrong digit is 500 and the
        move still happens. A blast zone is the whole score, and the move
        still happens (`game.bombs`). A crash is the move not happening
        at all, plus the tail, plus the score (`game.crash`).

        So crashes go first, then the rest, and each filter applies only
        while it leaves something to play. Cornered between a body and a
        4 we don't want, we take the 4.

        The bombs rarely force the issue, and that is the rule's doing
        rather than luck: nothing edible is ever placed inside a zone, so
        there is never a reason to be in one. Avoiding them costs no
        points at all.
        """
        # Empty when every direction crashes, which v7 made a real
        # position rather than a lost one. Callers fall back to an
        # arbitrary direction there and that is not a shrug: every crash
        # costs exactly the same, whatever was hit (`game.crash`).
        standing = self.non_crashing_moves
        free = [d for d in standing if not self._penalised(d)]
        return free or standing

    @property
    def non_crashing_moves(self) -> list[Direction]:
        """Directions that leave the snake somewhere new: everything but
        a body, an edge and the `#`.

        This used to be `survivable_moves`, and the rename is the v7 rule
        in one word. None of these moves is survival any more -- a crash
        is survived too, at the price in `game.crash` -- so what the list
        actually holds is the moves that are not crashes. Wrong digits
        stay in: those move the snake, they just cost.
        """
        return [d for d in Direction if not self._crashes(d)]

    # Kept under the old name for callers that only ever wanted "the moves
    # worth considering at all". There is nothing left that `survivable`
    # would mean on its own, since every move is survivable now.
    survivable_moves = non_crashing_moves

    @property
    def crashing_moves(self) -> list[Direction]:
        """The ones that do crash. Playable, when nothing else is."""
        return [d for d in Direction if self._crashes(d)]

    @property
    def untouchable(self) -> bool:
        """Whether a star is still protecting us (`game.star`)."""
        return is_invincible(self.invincible)

    @property
    def ramming_moves(self) -> list[Direction]:
        """Moves that run into the opponent while we are invincible,
        which cuts them like a shot and costs nothing.

        Empty without a star: the same move is an ordinary crash then.
        It works against an invincible rival too -- ramming is the only
        thing that cuts one, since a shot at one stops dead.
        """
        if not self.untouchable or self.opponent is None:
            return []
        return [
            d for d in Direction if step(self.me.head, d) in self.opponent.occupied
        ]

    def _penalised(self, direction: Direction) -> bool:
        """Whether the move costs 500 or more without being a crash: a
        digit we may not eat, or a cell inside a bomb's reach."""
        return self._wrong_bite(direction) or self._in_blast(direction)

    def _in_blast(self, direction: Direction) -> bool:
        """Whether the move ends the head inside a blast zone. Only the
        head sets a bomb off, so this is the only place it is asked."""
        return step(self.me.head, direction) in self.blast

    def blast_free_moves(self) -> list[Direction]:
        """Safe moves that also stay out of every blast zone, for callers
        that want to say so explicitly. Same list as `safe_moves` unless
        the zones are the only thing separating them."""
        return [d for d in self.safe_moves if not self._in_blast(d)]

    def _crashes(self, direction: Direction) -> bool:
        """Whether the move crashes: a body, the edge or the `#`.

        The `#` is in there rather than beside it, which it was not before
        v7. A wall bump used to be its own thing -- a flat 500 and a lost
        turn, explicitly not a death. Now every way of crashing has the
        same consequences, so the wall stopped being a special case and
        this is one predicate instead of two.
        """
        cell = step(self.me.head, direction)
        return not self.board.in_bounds(*cell) or cell in self.blocked

    def _wrong_bite(self, direction: Direction) -> bool:
        """Whether the move eats a digit that isn't the one we want."""
        digit = self.board.food_digits().get(step(self.me.head, direction))
        return digit is not None and digit != self.wanted

    def space_after(self, direction: Direction, *, contested: bool = True) -> int:
        """How many cells we could still reach after moving `direction`.

        With `contested=True` (the default) the opponent's next-move
        cells count as walls, which is what makes this a *survivable*
        space rather than a hopeful one -- see `contested`.
        """
        extra = self.contested if contested else frozenset()
        # A crash leaves us standing where we are, so the room it leaves is
        # the room we already have -- not the room on the far side of
        # whatever we hit. True of the `#` before v7 and of every crash
        # since (`game.crash`).
        landing = self.me.head if self._crashes(direction) else step(self.me.head, direction)
        return self.board.reachable_area(landing, self.blocked | extra)

    @property
    def uncontested_moves(self) -> list[Direction]:
        """Safe moves that still leave room for our whole body once the
        opponent has taken whatever cell they like -- the filter every
        tactic applies before it starts preferring things. Empty when
        every safe move can be squeezed that hard; callers fall back to
        the roomiest one instead of pretending there's a good option."""
        need = len(self.me.occupied)
        return [d for d in self.safe_moves if self.space_after(d) >= need]

    @classmethod
    def for_turn(cls, state: TurnState) -> "SafetyContext | None":
        """`None` when we have no snake on the board at all (e.g.
        already eliminated) -- callers fall back to an arbitrary
        direction in that case, same as before this was centralized."""
        board = state.board
        me = own_snake(board, state.side, is_invincible(state.invincible))
        if me is None:
            return None
        opponent = opponent_snake(
            board, state.side, is_invincible(state.their_invincible)
        )
        walls = frozenset(board.wall_positions())
        blocked = me.occupied | (opponent.occupied if opponent else frozenset()) | walls
        return cls(
            board=board,
            me=me,
            opponent=opponent,
            blocked=blocked,
            contested=_contested_cells(board, opponent, blocked),
            walls=walls,
            wanted=state.wanted,
            their_delay=state.their_delay,
            moves_left=state.moves_left,
            multiplier=state.multiplier,
            their_multiplier=state.their_multiplier,
            my_score=state.my_score,
            their_score=state.their_score,
            crashed=state.crashed,
            their_crashed=state.their_crashed,
            tail_food=frozenset(board.tail_food_positions(state.side)),
            shed=frozenset(board.shed_tail_positions(state.side)),
            blast=blast_zone(board.bombs()) if still_armed(state.remaining_moves) else frozenset(),
            shot_food=frozenset(board.shot_food_positions()),
            stars=frozenset(board.star_positions()),
            invincible=state.invincible,
            their_invincible=state.their_invincible,
        )


def _contested_cells(
    board: Board, opponent: Snake | None, blocked: frozenset[tuple[int, int]]
) -> frozenset[tuple[int, int]]:
    """The free cells the opponent's head can move into on their next turn.

    Moves alternate rather than resolve simultaneously -- `remaining_moves`
    drops by one per side in every logged match -- so the opponent always
    answers our move before we get another one. Every cell touching their
    head is therefore theirs to take the moment we commit, which is
    exactly how the logged deaths happened: in seven of eight, the move
    we played had ~200 cells of room by a static count and 1 once the
    opponent's reply was allowed for, while another safe move kept 200
    either way.
    """
    if opponent is None:
        return frozenset()
    head = opponent.head
    reachable = {step(head, d) for d in Direction if board.in_bounds(*step(head, d))}
    return frozenset(reachable - blocked)

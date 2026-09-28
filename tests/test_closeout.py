import random
import unittest

from bot.strategy import GreedyStrategy
from bot.tactics import StrategySelector, TacticalStrategy
from game.analysis import GameAnalysis
from game.board import Board
from game.closeout import DEATH_SWING, fatal_move, wins_by_ending_now
from game.direction import Direction, step
from game.safety import SafetyContext
from game.state import TurnState
from training.arena import DEATH_PENALTY, SURVIVOR_BONUS, SnakeGame
from training.closer import (
    ClosingStrategy,
    blind_to_close_outs,
    closing,
    unbounded_horizon,
    weighing_pickups,
)

_NEUTRAL = GameAnalysis(
    immediate_danger=False,
    i_am_trappable=False,
    opponent_trappable=False,
    attack_opportunity_score=0.0,
    can_reach_food=False,
    food_race_winnable=False,
    food_opportunity_score=0.0,
    my_reachable_space=0,
    opponent_reachable_space=0,
    board_crowded=False,
)


def _board(*rows: str) -> Board:
    width = max(len(row) for row in rows)
    return Board.parse("\n".join("|" + row.ljust(width) + "|" for row in rows))


def _state(board: Board, *, side: str = "A", lead: int = 0) -> TurnState:
    ours, theirs = (2000, 2000 - lead)
    score_1, score_2 = (ours, theirs) if side == "A" else (theirs, ours)
    return TurnState(
        game_id="g_1",
        turn_token="t_1",
        board=board,
        side=side,
        score_1=score_1,
        score_2=score_2,
    )


class WinsByEndingNowTest(unittest.TestCase):
    def test_a_lead_of_exactly_the_swing_is_a_tie_not_a_win(self):
        self.assertFalse(wins_by_ending_now(DEATH_SWING))

    def test_one_point_past_the_swing_wins(self):
        self.assertTrue(wins_by_ending_now(DEATH_SWING + 1))

    def test_trailing_never_wins_by_dying(self):
        self.assertFalse(wins_by_ending_now(-5000))

    def test_the_cushion_raises_the_bar(self):
        self.assertFalse(wins_by_ending_now(DEATH_SWING + 50, cushion=100))
        self.assertTrue(wins_by_ending_now(DEATH_SWING + 150, cushion=100))


class FatalMoveTest(unittest.TestCase):
    def _context(self, board: Board, side: str = "A") -> SafetyContext:
        context = SafetyContext.for_turn(_state(board, side=side))
        assert context is not None
        return context

    def test_leaving_the_board_is_preferred_over_any_body(self):
        # Head on the top edge: up leaves the board, down is our own neck.
        context = self._context(_board("  A  ", "  a  ", "  a  "))

        self.assertIs(fatal_move(context), Direction.UP)

    def test_the_wall_is_not_a_way_to_end_the_game(self):
        # Every escape but the `#` is open, and butting a `#` neither
        # kills nor moves us -- so the neck is the only real answer.
        context = self._context(_board("  #  ", "  A  ", "  a  ", "  a  "))

        self.assertIs(fatal_move(context), Direction.DOWN)

    def test_prefers_a_body_cell_over_our_own_tail(self):
        # A U-turned body: up is the neck, right is the tail of the same
        # snake. Whether a head may follow a vacating tail is the one
        # rule the logs never settled, so the neck wins.
        context = self._context(_board("  aa ", "  Aa ", "     "))
        head_up = step(context.me.head, Direction.UP)

        move = fatal_move(context)

        self.assertIn(move, (Direction.UP, Direction.RIGHT))
        self.assertEqual(step(context.me.head, move), head_up)

    def test_the_opponent_body_counts(self):
        context = self._context(_board("  b  ", " bB  ", "  A  ", "  a  "))

        self.assertIs(fatal_move(context), Direction.UP)

    def test_none_when_nothing_within_reach_kills(self):
        context = self._context(_board("     ", "  A  ", "     "))

        self.assertIsNone(fatal_move(context))


class SelectorTest(unittest.TestCase):
    def test_a_winning_lead_selects_the_close_out(self):
        selector = StrategySelector()
        state = _state(_board("  A  ", "  a  "), lead=DEATH_SWING + 1)

        self.assertIs(selector.select(state, _NEUTRAL), selector.close_out)

    def test_a_lead_that_would_only_tie_does_not(self):
        selector = StrategySelector()
        state = _state(_board("  A  ", "  a  "), lead=DEATH_SWING)

        self.assertIsNot(selector.select(state, _NEUTRAL), selector.close_out)

    def test_the_close_out_outranks_escaping(self):
        selector = StrategySelector()
        state = _state(_board("  A  ", "  a  "), lead=DEATH_SWING + 1)
        analysis = GameAnalysis(**{**_NEUTRAL.__dict__, "immediate_danger": True})

        self.assertIs(selector.select(state, analysis), selector.close_out)

    def test_the_cushion_reaches_the_selector(self):
        selector = StrategySelector(close_out_cushion=1000)
        state = _state(_board("  A  ", "  a  "), lead=DEATH_SWING + 500)

        self.assertIsNot(selector.select(state, _NEUTRAL), selector.close_out)


class TacticalStrategyCloseOutTest(unittest.TestCase):
    def test_the_move_played_on_a_winning_lead_is_a_fatal_one(self):
        board = _board("     ", "  A  ", "  a  ", "  a  ", "  b B", "     ")
        state = _state(board, lead=DEATH_SWING + 1)
        context = SafetyContext.for_turn(state)

        move = TacticalStrategy().choose_direction(state)

        self.assertNotIn(move, context.safe_moves)
        self.assertEqual(move, fatal_move(context))

    def test_the_same_position_one_point_short_is_played_out(self):
        board = _board("     ", "  A  ", "  a  ", "  a  ", "  b B", "     ")
        state = _state(board, lead=DEATH_SWING)
        context = SafetyContext.for_turn(state)

        self.assertIn(TacticalStrategy().choose_direction(state), context.safe_moves)


class NoSnakeTest(unittest.TestCase):
    def test_a_board_without_our_snake_still_answers(self):
        state = _state(_board("  b  ", "  B  "), lead=DEATH_SWING + 1)

        self.assertIn(StrategySelector().close_out.choose_move(state, _NEUTRAL), list(Direction))


class ArenaOpponentsTest(unittest.TestCase):
    """`training.closer`: the habit bolted onto another strategy, and the
    control that cannot do it."""

    def test_the_wrapper_ends_the_game_on_a_winning_lead(self):
        state = _state(_board("  A  ", "  a  ", "  a  "), lead=DEATH_SWING + 1)
        context = SafetyContext.for_turn(state)

        move = ClosingStrategy(GreedyStrategy()).choose_direction(state)

        self.assertNotIn(move, context.survivable_moves)

    def test_the_wrapper_otherwise_defers_to_what_it_wraps(self):
        state = _state(_board("  A  ", "  a  ", "  a  "), lead=DEATH_SWING)
        inner = GreedyStrategy()

        self.assertEqual(ClosingStrategy(inner).choose_direction(state), inner.choose_direction(state))

    def test_the_wrapper_forgets_through_to_what_it_wraps(self):
        forgotten = []
        inner = GreedyStrategy()
        inner.forget = forgotten.append

        ClosingStrategy(inner).forget("g_1")

        self.assertEqual(forgotten, ["g_1"])

    def test_the_factories_build_what_they_say(self):
        self.assertIsInstance(closing(GreedyStrategy)(), ClosingStrategy)
        self.assertIsInstance(weighing_pickups(0.0)(), TacticalStrategy)
        self.assertIsInstance(unbounded_horizon(), TacticalStrategy)

    def test_the_horizon_control_prices_against_the_whole_move_budget(self):
        control = unbounded_horizon()

        self.assertFalse(control._selector.food._search._bounded_horizon)

    def test_the_control_never_closes_a_game_out(self):
        state = _state(_board("  A  ", "  a  ", "  a  "), lead=100_000)
        context = SafetyContext.for_turn(state)

        self.assertIn(blind_to_close_outs().choose_direction(state), context.survivable_moves)


class ArenaEndToEndTest(unittest.TestCase):
    """The rule is only worth anything if the arena agrees a death stops
    the game -- which is the same thing the server does, and the reason
    the rule exists."""

    def _play_from(self, lead: int) -> tuple[SnakeGame, int]:
        """`training.arena.play`'s loop, with A's lead set up front."""
        game = SnakeGame(rng=random.Random(4), rows=15, cols=15)
        game.scores = {"A": lead, "B": 0}
        bot, other = TacticalStrategy(), TacticalStrategy()
        side, plies = "A", 0
        while game.remaining > 0 and game.dead is None:
            playing = bot if side == "A" else other
            game.apply(side, playing.choose_direction(game.state_for(side)))
            game.remaining -= 1
            plies += 1
            side = "B" if side == "A" else "A"
        return game, plies

    def test_a_winning_lead_ends_the_game_on_the_first_move(self):
        game, plies = self._play_from(DEATH_SWING + 1)

        self.assertEqual(game.dead, "A")
        self.assertEqual(plies, 1)
        self.assertGreater(
            game.scores["A"] + DEATH_PENALTY, game.scores["B"] + SURVIVOR_BONUS
        )

    def test_a_lead_one_point_short_is_not_cashed_in_yet(self):
        # It does end shortly after: surviving a turn pays a point, and a
        # point is all this lead was missing. What matters is that the
        # move budget, not the scoreboard, is what got it there.
        _, plies = self._play_from(DEATH_SWING)

        self.assertGreater(plies, 1)


if __name__ == "__main__":
    unittest.main()

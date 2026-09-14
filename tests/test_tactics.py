import unittest

from bot.tactics import (
    AggressiveStrategy,
    AttackStrategy,
    EscapeStrategy,
    FoodStrategy,
    StrategySelector,
    SurvivalStrategy,
    TacticalStrategy,
    TerritoryStrategy,
)
from game.analysis import GameAnalysis
from game.board import Board
from game.direction import Direction, step
from game.snake import opponent_snake, own_snake
from game.state import TurnState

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


def _analysis(**overrides) -> GameAnalysis:
    fields = _NEUTRAL.__dict__.copy()
    fields.update(overrides)
    return GameAnalysis(**fields)


def _state(board: Board, side: str = "A") -> TurnState:
    return TurnState(game_id="g_1", turn_token="t_1", board=board, side=side, score_1=0, score_2=0)


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


def _row_with(markers: dict[int, str], width: int = 9) -> str:
    chars = [" "] * width
    for col, ch in markers.items():
        chars[col] = ch
    return "|" + "".join(chars) + "|"


def _opponent_squeeze_board() -> Board:
    """A B-shaped opponent boxed into the middle of a walled corridor, with
    our A one row below -- shared by Attack/AggressiveStrategyTest's
    "minimizes the opponent's reachable space" case."""
    rows = [
        _row_with({c: "a" for c in range(9)}),
        _row_with({0: "a", 2: "B", 4: "a", 8: "a"}),
        _row_with({0: "a", 3: "A", 4: " ", 8: "a"}),
        _row_with({0: "a", 4: "a", 8: "a"}),
        _row_with({c: "a" for c in range(9)}),
    ]
    return Board.parse("\n".join(rows))


def _safe_directions(board: Board, head: tuple[int, int], blocked: frozenset) -> list[Direction]:
    return [d for d in Direction if board.in_bounds(*step(head, d)) and step(head, d) not in blocked]


def _best_possible_opponent_space(board, me, opponent, safe: list[Direction]) -> int:
    opponent_base = (opponent.occupied - {opponent.head}) | me.occupied
    return min(board.reachable_area(opponent.head, opponent_base | {step(me.head, d)}) for d in safe)


def _opponent_space_for_move(board, me, opponent, move: Direction) -> int:
    opponent_base = (opponent.occupied - {opponent.head}) | me.occupied
    return board.reachable_area(opponent.head, opponent_base | {step(me.head, move)})


class StrategySelectorTest(unittest.TestCase):
    def test_escape_overrides_a_strong_attack_opportunity(self):
        # The exact safety example from the spec: a near-maximal attack
        # score must not override immediate danger.
        selector = StrategySelector()
        analysis = _analysis(attack_opportunity_score=0.95, immediate_danger=True)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.escape)

    def test_escape_selected_when_trappable_even_without_immediate_danger(self):
        selector = StrategySelector()
        analysis = _analysis(i_am_trappable=True, attack_opportunity_score=0.99)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.escape)

    def test_attack_selected_when_score_meets_the_threshold(self):
        selector = StrategySelector(attack_threshold=0.7)
        analysis = _analysis(attack_opportunity_score=0.7)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.attack)

    def test_attack_not_selected_below_threshold(self):
        selector = StrategySelector(attack_threshold=0.7)
        analysis = _analysis(attack_opportunity_score=0.69)

        self.assertIsNot(selector.select(_state(Board.parse(_row(""))), analysis), selector.attack)

    def test_attack_selected_when_opponent_trappable_even_below_threshold(self):
        selector = StrategySelector(attack_threshold=0.7)
        analysis = _analysis(opponent_trappable=True, attack_opportunity_score=0.0)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.attack)

    def test_aggressive_selected_when_score_clears_its_threshold_but_not_attacks(self):
        selector = StrategySelector(attack_threshold=0.7, aggressive_threshold=0.3)
        analysis = _analysis(attack_opportunity_score=0.4)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.aggressive)

    def test_aggressive_not_selected_below_its_threshold(self):
        selector = StrategySelector(aggressive_threshold=0.3)
        analysis = _analysis(attack_opportunity_score=0.29)

        self.assertIsNot(selector.select(_state(Board.parse(_row(""))), analysis), selector.aggressive)

    def test_attack_takes_priority_over_aggressive_when_both_thresholds_are_met(self):
        selector = StrategySelector(attack_threshold=0.7, aggressive_threshold=0.3)
        analysis = _analysis(attack_opportunity_score=0.8)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.attack)

    def test_food_selected_when_reachable_winnable_and_above_threshold(self):
        selector = StrategySelector(food_threshold=0.6)
        analysis = _analysis(can_reach_food=True, food_race_winnable=True, food_opportunity_score=0.6)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.food)

    def test_food_not_selected_if_unreachable_even_with_a_high_score(self):
        selector = StrategySelector()
        analysis = _analysis(can_reach_food=False, food_race_winnable=True, food_opportunity_score=0.99)

        self.assertIsNot(selector.select(_state(Board.parse(_row(""))), analysis), selector.food)

    def test_food_still_selected_when_no_race_is_winnable(self):
        # Losing the race to every piece of food is a reason to head for
        # a different piece, not to stop eating: dropping to
        # TerritoryStrategy here cost 34% of the turns in the logged
        # full-length losses.
        selector = StrategySelector()
        analysis = _analysis(can_reach_food=True, food_race_winnable=False, food_opportunity_score=0.99)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.food)

    def test_food_not_selected_below_threshold(self):
        selector = StrategySelector(food_threshold=0.6)
        analysis = _analysis(can_reach_food=True, food_race_winnable=True, food_opportunity_score=0.59)

        self.assertIsNot(selector.select(_state(Board.parse(_row(""))), analysis), selector.food)

    def test_default_attack_threshold_only_fires_on_a_total_squeeze(self):
        # Hunting on a merely promising score cost food and doubled our own
        # deaths across 250 offline matches per setting -- see the constants
        # in bot.tactics. A trapped opponent is still worth finishing.
        selector = StrategySelector()
        state = _state(Board.parse(_row("")))

        self.assertIsNot(selector.select(state, _analysis(attack_opportunity_score=0.99)), selector.attack)
        self.assertIs(selector.select(state, _analysis(attack_opportunity_score=1.0)), selector.attack)
        self.assertIs(selector.select(state, _analysis(opponent_trappable=True)), selector.attack)

    def test_survival_selected_when_board_crowded_and_nothing_else_applies(self):
        selector = StrategySelector()
        analysis = _analysis(board_crowded=True)

        self.assertIs(selector.select(_state(Board.parse(_row(""))), analysis), selector.survival)

    def test_territory_is_the_default(self):
        selector = StrategySelector()

        self.assertIs(selector.select(_state(Board.parse(_row(""))), _NEUTRAL), selector.territory)

    def test_thresholds_are_configurable(self):
        # Same score (0.4), two selectors, two different outcomes: proves
        # the threshold is a real constructor parameter, not a constant
        # baked into the selection logic.
        analysis = _analysis(attack_opportunity_score=0.4)
        state = _state(Board.parse(_row("")))

        lenient = StrategySelector(attack_threshold=0.3)
        self.assertIs(lenient.select(state, analysis), lenient.attack)

        strict = StrategySelector()  # default threshold (1.0) is stricter
        self.assertIsNot(strict.select(state, analysis), strict.attack)

    def test_strategies_are_instantiated_once_and_reused(self):
        selector = StrategySelector()

        self.assertIsInstance(selector.escape, EscapeStrategy)
        self.assertIsInstance(selector.attack, AttackStrategy)
        self.assertIsInstance(selector.aggressive, AggressiveStrategy)
        self.assertIsInstance(selector.food, FoodStrategy)
        self.assertIsInstance(selector.survival, SurvivalStrategy)
        self.assertIsInstance(selector.territory, TerritoryStrategy)

        state = _state(Board.parse(_row("")))
        first = selector.select(state, _NEUTRAL)
        second = selector.select(state, _NEUTRAL)
        self.assertIs(first, second)
        self.assertIs(first, selector.territory)


class EscapeStrategyTest(unittest.TestCase):
    def test_does_not_repeat_the_self_collision_from_game_0ceb7cf0(self):
        rows = [
            _row(""),
            _row(""),
            _row("  a"),
            _row("  a"),
            _row("  A"),
            _row(""),
            _row(""),
            _row("        1"),
            _row(""),
            _row("            1"),
            _row(""),
            _row(""),
            _row(""),
            _row("           bb"),
            _row("      1    B"),
        ]
        data = {
            "board": "\n".join(rows) + "\n",
            "side": "B",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "turn_token": "t_1",
            "game_id": "g_1",
        }
        state = TurnState.from_event_data(data)

        move = EscapeStrategy().choose_move(state, _NEUTRAL)

        self.assertNotEqual(move, Direction.UP, "would crash into our own body at (13, 11)")

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = EscapeStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = EscapeStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class AttackStrategyTest(unittest.TestCase):
    def test_minimizes_the_opponents_reachable_space_among_safe_moves(self):
        board = _opponent_squeeze_board()
        state = _state(board)

        me = own_snake(board, "A")
        opponent = opponent_snake(board, "A")
        safe = _safe_directions(board, me.head, me.occupied | opponent.occupied)
        best_possible = _best_possible_opponent_space(board, me, opponent, safe)

        move = AttackStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(_opponent_space_for_move(board, me, opponent, move), best_possible)

    def test_does_not_wall_itself_into_a_sealed_room_to_attack(self):
        # Same 2x2 sealed room as GreedyStrategyTest's trap regression,
        # with an opponent present too -- confirms the trap filter is
        # applied before ranking by opponent-space reduction, not after.
        rows = ["  a   ", "1 A  b", "aa    "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = AttackStrategy().choose_move(state, _NEUTRAL)

        self.assertNotEqual(move, Direction.LEFT, "would seal us into the 2x2 room")

    def test_no_opponent_falls_back_to_any_open_move(self):
        state = _state(Board.parse(_row(" A")))

        move = AttackStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = AttackStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = AttackStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class AggressiveStrategyTest(unittest.TestCase):
    def test_minimizes_the_opponents_reachable_space_among_safe_moves(self):
        # Same fixture and assertion as AttackStrategyTest's: with no tie
        # to break, the added distance tiebreak never kicks in, so this
        # should still land on whichever move squeezes the opponent most.
        board = _opponent_squeeze_board()
        state = _state(board)

        me = own_snake(board, "A")
        opponent = opponent_snake(board, "A")
        safe = _safe_directions(board, me.head, me.occupied | opponent.occupied)
        best_possible = _best_possible_opponent_space(board, me, opponent, safe)

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(_opponent_space_for_move(board, me, opponent, move), best_possible)

    def test_ties_on_opponent_space_are_broken_by_moving_toward_them(self):
        # Wide-open board -- moving in any of the 4 directions leaves the
        # opponent's reachable space identically at 63 cells (confirmed
        # by direct computation: an open rectangle has no articulation
        # points here, so blocking any one interior cell near our head
        # doesn't change how much of the board the opponent can still
        # reach). AttackStrategy's plain `min(key=opponent_space_after)`
        # would settle for whichever direction happens to iterate first
        # among the tie (UP); this strategy's added distance tiebreak
        # should instead pick RIGHT, the only direction that closes the
        # distance to the opponent (dist 4 vs. 6 for the other three),
        # since they're in the same row six columns to our right.
        rows = ["." * 13 for _ in range(5)]
        rows[2] = "......A....B."
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        self.assertEqual(AttackStrategy().choose_move(state, _NEUTRAL), Direction.UP)

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(move, Direction.RIGHT)

    def test_does_not_wall_itself_into_a_sealed_room_to_attack(self):
        rows = ["  a   ", "1 A  b", "aa    "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertNotEqual(move, Direction.LEFT, "would seal us into the 2x2 room")

    def test_no_opponent_falls_back_to_any_open_move(self):
        state = _state(Board.parse(_row(" A")))

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = AggressiveStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class FoodStrategyTest(unittest.TestCase):
    def test_moves_toward_reachable_food(self):
        state = _state(Board.parse(_row("") + "\n" + _row(" A  1") + "\n" + _row("")))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(move, Direction.RIGHT)

    def test_avoids_a_dead_end_even_when_food_is_inside_it(self):
        rows = ["a    ", "1A   ", "a    "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertNotEqual(move, Direction.LEFT, "would strand us in a 1-cell dead end")

    def test_no_food_on_the_board_falls_back_to_the_roomiest_safe_move(self):
        state = _state(Board.parse(_row("  A")))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_gives_up_on_food_when_every_move_leads_somewhere_too_tight(self):
        # A five-cell snake with one free cell below its head and the food
        # sitting in it: eating here fills the only pocket we have.
        rows = ["|aaA|", "|aa1|"]
        state = _state(Board.parse("\n".join(rows)))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(move, Direction.DOWN, "the only safe move, food or not")

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = FoodStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class SurvivalStrategyTest(unittest.TestCase):
    def test_avoids_a_sealed_room_even_though_it_is_roomy_by_size(self):
        rows = ["  a   ", "1 A   ", "aa    "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = SurvivalStrategy().choose_move(state, _NEUTRAL)

        self.assertNotEqual(move, Direction.LEFT, "would seal us into the 2x2 room")

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = SurvivalStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = SurvivalStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class TerritoryStrategyTest(unittest.TestCase):
    def test_prefers_the_roomier_direction(self):
        row = "B" + "." * 6 + "A" + "." * 12 + "b"
        state = _state(Board.parse("|" + row + "|"))

        move = TerritoryStrategy().choose_move(state, _NEUTRAL)

        self.assertEqual(move, Direction.RIGHT)

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = TerritoryStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = TerritoryStrategy().choose_move(state, _NEUTRAL)

        self.assertIn(move, list(Direction))


class TacticalStrategyWatchTest(unittest.TestCase):
    """`TacticalStrategy` is where the opponent's stalling is remembered
    between turns (see game/hesitation.py)."""

    def _state(self, game_id: str = "g") -> TurnState:
        rows = ["|A    B   |", "|    1    |", "|2 3 4 5  |"]  # B two steps from the 1
        return TurnState(
            game_id=game_id, turn_token="t", board=Board.parse("\n".join(rows)),
            side="A", score_1=0, score_2=0,
        )

    def test_the_stall_count_is_written_onto_the_state_before_deciding(self):
        strategy = TacticalStrategy()
        first, second, third = self._state(), self._state(), self._state()

        strategy.choose_direction(first)
        strategy.choose_direction(second)
        strategy.choose_direction(third)

        self.assertEqual((first.their_delay, second.their_delay, third.their_delay), (0, 1, 2))

    def test_forgetting_the_game_starts_the_count_over(self):
        strategy = TacticalStrategy()
        strategy.choose_direction(self._state())
        strategy.choose_direction(self._state())
        strategy.forget("g")
        fresh = self._state()

        strategy.choose_direction(fresh)

        self.assertEqual(fresh.their_delay, 0)

    def test_a_long_standoff_only_counts_while_we_trail(self):
        from game.hesitation import STANDOFF_TURNS

        board = Board.parse("|A        |\n|    1   B|\n|2 3 4 5  |")  # B hovers seven steps off

        def state(score_1: int) -> TurnState:
            return TurnState(
                game_id="g", turn_token="t", board=board, side="A", score_1=score_1, score_2=100,
            )

        level, behind = TacticalStrategy(), TacticalStrategy()
        for _ in range(STANDOFF_TURNS + 2):
            drawn, trailing = state(100), state(50)
            level.choose_direction(drawn)
            behind.choose_direction(trailing)

        self.assertEqual(drawn.their_delay, 0)
        self.assertEqual(trailing.their_delay, 1)


class TacticalStrategyTest(unittest.TestCase):
    def test_delegates_to_the_selected_tactic_with_the_computed_analysis(self):
        received = {}

        class _StubTactic:
            def choose_move(self, state, analysis):
                received["move_analysis"] = analysis
                return Direction.LEFT

        class _StubSelector:
            def select(self, state, analysis):
                received["select_analysis"] = analysis
                return _StubTactic()

        state = _state(Board.parse(_row(" A")))
        strategy = TacticalStrategy(selector=_StubSelector())

        move = strategy.choose_direction(state)

        self.assertEqual(move, Direction.LEFT)
        self.assertIsInstance(received["select_analysis"], GameAnalysis)
        # Same GameAnalysis object reaches both the selector and the
        # chosen tactic -- computed once per turn, not recomputed.
        self.assertIs(received["select_analysis"], received["move_analysis"])

    def test_uses_a_default_selector_when_none_is_given(self):
        self.assertIsInstance(TacticalStrategy()._selector, StrategySelector)

    def test_open_board_with_no_opponent_falls_through_to_territory(self):
        # No opponent, no food, no danger -- every earlier tier in
        # StrategySelector's priority order is a no-op, so this exercises
        # the full pipeline landing on TerritoryStrategy's own choice:
        # the direction with more room behind it (10 open cells right of
        # the head vs. 3 to the left).
        row = "." * 3 + "A" + "." * 10
        state = _state(Board.parse("|" + row + "|"))

        move = TacticalStrategy().choose_direction(state)

        self.assertEqual(move, Direction.RIGHT)

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        state = _state(Board.parse("\n".join("|" + r + "|" for r in rows)))

        move = TacticalStrategy().choose_direction(state)

        self.assertIn(move, list(Direction))

    def test_no_own_snake_falls_back_without_raising(self):
        state = _state(Board.parse(_row("")))

        move = TacticalStrategy().choose_direction(state)

        self.assertIn(move, list(Direction))


if __name__ == "__main__":
    unittest.main()


class LoggedDeathRegressionTest(unittest.TestCase):
    """The two clearest logged losses where the move we played had ~200
    cells of room by a static flood-fill and one cell of room once the
    opponent's next move was allowed for -- while another safe move kept
    ~200 either way. Both were followed one turn later by a board with no
    safe move at all, and a -500/+1000 swing.

    Across all eight logged deaths the new selection changes the move at
    this last-decision point in five; the other three had a single safe
    move left by then, i.e. the mistake was already several turns old.
    """

    def _move_for(self, rows: list[str], side: str) -> Direction:
        state = TurnState.from_event_data(
            {
                "board": "\n".join(rows) + "\n",
                "side": side,
                "score_1": 0,
                "score_2": 0,
                "turn_token": "t_1",
                "game_id": "g_1",
            }
        )
        return TacticalStrategy().choose_direction(state)

    def test_does_not_step_into_the_sealed_corridor_from_game_37aa1108(self):
        rows = [
            _row(""),
            _row("      1"),
            _row("1"),
            _row(""),
            _row(""),
            _row(""),
            _row("    a"),
            _row("    aaaaaA"),
            _row("      aa 1"),
            _row("        B"),
            _row("        b"),
            _row("bbbbbbbbb"),
            _row(""),
            _row(""),
            _row(""),
        ]

        move = self._move_for(rows, side="B")

        self.assertNotEqual(move, Direction.UP, "opponent's head at (7, 9) seals (8, 8)'s only exit")

    def test_does_not_step_into_the_sealed_corridor_from_game_3d593dda(self):
        rows = [
            _row("   bbbbbb"),
            _row("   bbbbbb"),
            _row("   b   1b"),
            _row("   b"),
            _row("   b A"),
            _row("   b aaa"),
            _row("   bB  a"),
            _row("       a"),
            _row("       a"),
            _row("       a  1"),
            _row("       a"),
            _row("       a"),
            _row("       a"),
            _row(" 1     a"),
            _row("       aaaa"),
        ]

        move = self._move_for(rows, side="B")

        self.assertNotEqual(move, Direction.UP, "opponent's head at (4, 5) seals (5, 4)'s only exit")

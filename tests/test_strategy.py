import random
import unittest

from bot.strategy import (
    GreedyStrategy,
    LookaheadStrategy,
    MonteCarloStrategy,
    RandomStrategy,
    TrapDetectionStrategy,
    _food_seeking_move,
    _roomiest,
)
from game.board import Board
from game.direction import Direction
from game.safety import SafetyContext
from game.state import TurnState


def _row(content: str, width: int = 15) -> str:
    return "|" + content.ljust(width) + "|"


class RandomStrategyTest(unittest.TestCase):
    def test_returns_a_valid_direction(self):
        state = TurnState(
            game_id="g_1",
            turn_token="t_1",
            board=Board.parse("...\n...\n..."),
            side="N",
            score_1=0,
            score_2=0,
        )
        direction = RandomStrategy().choose_direction(state)
        self.assertIn(direction, list(Direction))


class GreedyStrategyTest(unittest.TestCase):
    def test_does_not_repeat_the_self_collision_from_game_0ceb7cf0(self):
        # Board taken verbatim (via `_row`) from logs/game_0ceb7cf0-....log,
        # the turn right before the bot lost by moving "up" into its own
        # body at (13, 11). Our head 'B' is at (14, 11), body 'bb' at
        # (13, 11)-(13, 12), nearest food '*' at (14, 6).
        rows = [
            _row(""),
            _row(""),
            _row("  a"),
            _row("  a"),
            _row("  A"),
            _row(""),
            _row(""),
            _row("        *"),
            _row(""),
            _row("            *"),
            _row(""),
            _row(""),
            _row(""),
            _row("           bb"),
            _row("      *    B"),
        ]
        data = {
            "board": "\n".join(rows) + "\n",
            "rows": 15,
            "cols": 15,
            "side": "B",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "turn_token": "t_1",
            "game_id": "g_1",
        }
        state = TurnState.from_event_data(data)

        direction = GreedyStrategy().choose_direction(state)

        self.assertNotEqual(direction, Direction.UP, "would crash into our own body at (13, 11)")
        self.assertIn(direction, (Direction.LEFT, Direction.RIGHT))  # both are safe

    def test_avoids_walls(self):
        # Head 'A' in the top-left corner: up and left both go out of bounds.
        board = Board.parse(_row("A") + "\n" + _row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertIn(direction, (Direction.DOWN, Direction.RIGHT))

    def test_avoids_opponent_snake(self):
        # Head 'A' at (2,2); opponent body 'b' immediately to its right,
        # opponent head 'B' immediately below -- both must be avoided,
        # leaving up/left as the only safe directions.
        board = Board.parse(
            "\n".join(
                [
                    _row("", width=5),
                    _row("", width=5),
                    _row("  Ab", width=5),
                    _row("  B", width=5),
                    _row("", width=5),
                ]
            )
        )
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertIn(direction, (Direction.UP, Direction.LEFT))

    def test_moves_toward_nearest_food(self):
        # Head 'A' at (1,1) on an open board with food two cells to the right.
        board = Board.parse(_row("") + "\n" + _row(" A  *") + "\n" + _row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.RIGHT)

    def test_avoids_a_dead_end_even_when_food_is_inside_it(self):
        # Regression for the trap in logs/game_04273e16-...: the bot coiled
        # into a shared pocket with the opponent over several turns until
        # every direction was blocked. A single 1-step lookahead can't see
        # a dead end coming, so this checks the flood-fill guard: food sits
        # one step to the left, inside a 1-cell pocket sealed by our own
        # body -- picking it would strand us there. Up/down/right lead to
        # open space instead.
        rows = ["a    ", "*A   ", "a    "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertNotEqual(direction, Direction.LEFT, "would strand us in a 1-cell dead end")
        self.assertIn(direction, (Direction.UP, Direction.DOWN, Direction.RIGHT))

    def test_when_every_safe_move_is_cramped_picks_the_roomiest(self):
        # Both up and down lead into dead ends smaller than our own body
        # (11 cells: 10 walls + head); down's 2-cell pocket beats up's
        # 1-cell pocket, even with no food to chase either way.
        rows = [
            "  a  ",
            " a a ",
            " aAa ",
            " a a ",
            " a a ",
            "  a  ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.DOWN)

    def test_prefers_food_it_would_reach_before_the_opponent(self):
        # Coordinates lifted straight from logs/game_2bb9eb7c-...: our head
        # was 5 steps from one food but the opponent was only 4 (a race we
        # lose), while a food twice as far by raw distance (8 steps) had
        # the opponent at 11 (a race we win). The bot actually chased the
        # nearer, unwinnable one and lost the race for real.
        def _row_with(markers: dict[int, str], width: int = 12) -> str:
            chars = [" "] * width
            for col, ch in markers.items():
                chars[col] = ch
            return "|" + "".join(chars) + "|"

        rows = [_row_with({}) for _ in range(11)]
        rows[4] = _row_with({4: "*", 9: "A"})  # our head; nearer, unwinnable food
        rows[7] = _row_with({3: "B"})  # opponent head
        rows[10] = _row_with({11: "*"})  # farther, winnable food

        board = Board.parse("\n".join(rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        # Winning move heads toward (10, 11): down and/or right reduce
        # distance to it; left/up would chase the losing food instead.
        self.assertIn(direction, (Direction.DOWN, Direction.RIGHT))

    def test_prefers_a_farther_food_that_sets_up_a_shorter_second_hop(self):
        # No opponent, so it's purely a choice between two reachable food:
        # one 3 steps away with nothing else nearby, one 4 steps away but
        # sitting right next to a third food. Head-to-head simulation (400
        # matches) showed this 2-step lookahead beating pure nearest-food
        # selection on points (~48% vs ~39%, rest ties) -- eating doesn't
        # strand the bot far from the next opportunity. (A later pass
        # weighting the second hop fully instead of at half held up too,
        # ~47% vs ~44% over 600 matches, and only makes this case sharper.)
        def _row_with(markers: dict[int, str], width: int = 13) -> str:
            chars = [" "] * width
            for col, ch in markers.items():
                chars[col] = ch
            return "|" + "".join(chars) + "|"

        rows = [_row_with({}) for _ in range(5)]
        rows[2] = _row_with({3: "*", 6: "A", 10: "*", 11: "*"})  # near/lone, head, far/paired x2

        board = Board.parse("\n".join(rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        # Pure nearest-food would go left for the lone food 3 steps away;
        # the paired food 4 steps to the right wins on chain cost instead.
        self.assertEqual(direction, Direction.RIGHT)

    def test_weighting_the_second_hop_fully_can_change_the_target(self):
        # Food at (0,0)/(0,1) (paired, 1 apart) and a lone food at (0,13);
        # head at (0,10). Weighting the second hop at half (as originally
        # shipped) would pick the lone food 3 steps away (cost 3 + 0.5*12
        # = 9) over the paired one 9 steps away (cost 9 + 0.5*1 = 9.5).
        # Weighting it fully flips that: lone costs 3 + 12 = 15, paired
        # costs 9 + 1 = 10 -- confirming the weight is actually load-bearing,
        # not just a coefficient that happens not to matter in practice.
        def _row_with(markers: dict[int, str], width: int = 15) -> str:
            chars = [" "] * width
            for col, ch in markers.items():
                chars[col] = ch
            return "|" + "".join(chars) + "|"

        board = Board.parse(_row_with({0: "*", 1: "*", 10: "A", 13: "*"}))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.LEFT)

    def test_ignores_unreachable_food_behind_a_sealed_wall(self):
        # Food at (0, 0) is sealed in a fully walled 1-cell corner (its
        # only two neighbors are both our own body) -- straight-line
        # distance says it's close, but there's no path to it at all.
        rows = [
            "*a   ",
            "a    ",
            "  A  ",
            "     ",
            "    *",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.DOWN)  # toward the only reachable food, at (4, 4)

    def test_food_exists_but_none_of_it_is_reachable(self):
        # The only food is sealed in a fully walled 3x3 box; our own body
        # forms those walls, so it's simultaneously "food exists" and "none
        # of it is in reachable_food" -- distinct from the sealed-1x1-corner
        # case above, which still leaves other, reachable food on the board.
        rows = [
            "  aaa  ",
            "  a*a  ",
            "  aaa  ",
            "       ",
            "   A   ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_no_own_snake_on_board_falls_back_without_raising(self):
        board = Board.parse(_row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_with_no_food_heads_for_open_space_instead_of_wandering_randomly(self):
        # No food anywhere: left leads into a 6-cell corridor, right into a
        # 12-cell one. Logged matches showed the bot losing food races by a
        # count that tracked the score gap almost exactly; comparing this
        # random fallback against heading for open space in 150 simulated
        # head-to-head matches showed the latter winning on points more
        # often (67 vs 60, 23 ties) -- better positioned for whichever
        # food spawns next, instead of a coin flip.
        row = "B" + "." * 6 + "A" + "." * 12 + "b"
        board = Board.parse("|" + row + "|")
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = GreedyStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.RIGHT)


class TrapDetectionStrategyTest(unittest.TestCase):
    def test_avoids_a_sealed_room_that_greedy_strategy_walks_into_for_food(self):
        # A 2x2 room -- (0,0),(0,1),(1,0),(1,1) -- big enough to fit our
        # 4-long body (roomy by size alone), but its only exit is back
        # through our own current head at (1,2): the instant we step in,
        # that exit becomes body and seals behind us. Food sits inside to
        # make it tempting.
        rows = [
            "  a   ",
            "* A   ",
            "aa    ",
            "      ",
            "      ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        # GreedyStrategy's size-only check is fooled: the room is roomy
        # (4 cells >= body length 4), so it walks in for the food.
        self.assertEqual(GreedyStrategy().choose_direction(state), Direction.LEFT)

        # TrapDetectionStrategy's enclosure check isn't fooled.
        direction = TrapDetectionStrategy().choose_direction(state)
        self.assertNotEqual(direction, Direction.LEFT, "would seal us into the 2x2 room")
        self.assertIn(direction, (Direction.UP, Direction.DOWN, Direction.RIGHT))

    def test_does_not_repeat_the_self_collision_from_game_0ceb7cf0(self):
        # Same board as GreedyStrategyTest's version of this regression --
        # confirms the shared "safe" (no instant collision) filter still
        # holds for this strategy too.
        rows = [
            _row(""),
            _row(""),
            _row("  a"),
            _row("  a"),
            _row("  A"),
            _row(""),
            _row(""),
            _row("        *"),
            _row(""),
            _row("            *"),
            _row(""),
            _row(""),
            _row(""),
            _row("           bb"),
            _row("      *    B"),
        ]
        data = {
            "board": "\n".join(rows) + "\n",
            "rows": 15,
            "cols": 15,
            "side": "B",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "turn_token": "t_1",
            "game_id": "g_1",
        }
        state = TurnState.from_event_data(data)

        direction = TrapDetectionStrategy().choose_direction(state)

        self.assertNotEqual(direction, Direction.UP, "would crash into our own body at (13, 11)")

    def test_when_every_safe_move_is_trapped_picks_the_roomiest(self):
        # Both up and down lead into fully sealed dead ends (10 walls +
        # head, own body length 11); down's 2-cell pocket beats up's
        # 1-cell pocket even though neither has any real exit.
        rows = [
            "  a  ",
            " a a ",
            " aAa ",
            " a a ",
            " a a ",
            "  a  ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = TrapDetectionStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.DOWN)

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = TrapDetectionStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_with_no_food_and_multiple_open_directions_does_not_raise(self):
        # Wide open board, no food, no walls: every direction is both safe
        # and (trivially) not cut off from the rest of the board, so this
        # exercises the "no food -- pick the roomiest open direction"
        # fallback with more than one candidate tied at the full open area.
        rows = ["     ", "     ", "  A  ", "     ", "     "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = TrapDetectionStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_no_own_snake_on_board_falls_back_without_raising(self):
        board = Board.parse(_row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = TrapDetectionStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))


class LookaheadStrategyTest(unittest.TestCase):
    def test_rejects_depth_outside_three_to_eight(self):
        with self.assertRaises(ValueError):
            LookaheadStrategy(depth=2)
        with self.assertRaises(ValueError):
            LookaheadStrategy(depth=9)
        LookaheadStrategy(depth=3)  # boundaries are inclusive
        LookaheadStrategy(depth=8)

    def test_avoids_a_sealed_room_that_greedy_strategy_walks_into_for_food(self):
        # Same trap as TrapDetectionStrategyTest: a 2x2 room roomy enough
        # by size alone, but sealed the instant we step in since its only
        # exit is back through our own current head.
        rows = [
            "  a   ",
            "* A   ",
            "aa    ",
            "      ",
            "      ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertNotEqual(direction, Direction.LEFT, "would seal us into the 2x2 room")
        self.assertIn(direction, (Direction.UP, Direction.DOWN, Direction.RIGHT))

    def test_avoids_a_short_dead_end_lure_that_greedy_strategy_falls_for(self):
        # A 2-cell dead-end pocket (with food) walled off by an opponent
        # cell -- so it doesn't inflate our own body length past what
        # "roomy" requires -- versus a 10-cell corridor the other way.
        # GreedyStrategy's size check alone is fooled by the bait; a real
        # multi-turn simulation sees the pocket runs out of room almost
        # immediately (survives 1 more move) while the corridor comfortably
        # survives the full lookahead horizon.
        row = "B*.A..........b"
        board = Board.parse("|" + row + "|")
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        self.assertEqual(GreedyStrategy().choose_direction(state), Direction.LEFT)

        direction = LookaheadStrategy(depth=5).choose_direction(state)
        self.assertEqual(direction, Direction.RIGHT)

    def test_does_not_repeat_the_self_collision_from_game_0ceb7cf0(self):
        rows = [
            _row(""),
            _row(""),
            _row("  a"),
            _row("  a"),
            _row("  A"),
            _row(""),
            _row(""),
            _row("        *"),
            _row(""),
            _row("            *"),
            _row(""),
            _row(""),
            _row(""),
            _row("           bb"),
            _row("      *    B"),
        ]
        data = {
            "board": "\n".join(rows) + "\n",
            "rows": 15,
            "cols": 15,
            "side": "B",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "turn_token": "t_1",
            "game_id": "g_1",
        }
        state = TurnState.from_event_data(data)

        direction = LookaheadStrategy().choose_direction(state)

        self.assertNotEqual(direction, Direction.UP, "would crash into our own body at (13, 11)")

    def test_when_every_safe_move_dies_within_the_horizon_picks_the_longest_survivor(self):
        # Both up and down lead into fully sealed dead ends (10 walls +
        # head, own body length 11); down's 2-cell pocket survives longer
        # than up's 1-cell pocket even though neither reaches full depth.
        rows = [
            "  a  ",
            " a a ",
            " aAa ",
            " a a ",
            " a a ",
            "  a  ",
        ]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.DOWN)

    def test_moves_toward_nearest_food_when_all_directions_survive_fully(self):
        board = Board.parse(_row("") + "\n" + _row(" A  *") + "\n" + _row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.RIGHT)

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_no_own_snake_on_board_falls_back_without_raising(self):
        board = Board.parse(_row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_with_no_food_heads_for_open_space_instead_of_wandering_randomly(self):
        # No food anywhere: left leads into a 6-cell corridor, right into a
        # 12-cell one -- both comfortably survive the full default depth-5
        # lookahead (tying there), so the choice comes down to the "no
        # food" fallback added after logged matches showed the random
        # version losing food races on points more often than not.
        row = "B" + "." * 6 + "A" + "." * 12 + "b"
        board = Board.parse("|" + row + "|")
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = LookaheadStrategy().choose_direction(state)

        self.assertEqual(direction, Direction.RIGHT)


class MonteCarloStrategyTest(unittest.TestCase):
    def test_rejects_non_positive_max_depth_or_simulations(self):
        with self.assertRaises(ValueError):
            MonteCarloStrategy(max_depth=0)
        with self.assertRaises(ValueError):
            MonteCarloStrategy(simulations_per_move=0)

    def test_avoids_a_sealed_room_favored_by_random_rollouts(self):
        # A 2x2 room at (0,0),(0,1),(1,0),(1,1) walled off by our own
        # 5-segment body -- head(0,2)-(1,2)-(2,2)-(2,1)-(2,0) -- with open
        # board to the right. Rolling out random-but-safe play from both
        # candidates shows a real gap: entering the room means a length-5
        # snake bouncing around 4 cells, prone to self-collision within
        # the horizon; the open side has room to spare. Seeded for a
        # reproducible outcome (Monte Carlo is inherently statistical).
        def _row_with(markers: dict[int, str], width: int = 8) -> str:
            chars = ["."] * width
            for col, ch in markers.items():
                chars[col] = ch
            return "|" + "".join(chars) + "|"

        rows = [_row_with({}) for _ in range(8)]
        rows[0] = _row_with({2: "A"})
        rows[1] = _row_with({2: "a"})
        rows[2] = _row_with({0: "a", 1: "a", 2: "a"})
        board = Board.parse("\n".join(rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        strategy = MonteCarloStrategy(max_depth=20, simulations_per_move=300, rng=random.Random(5))

        direction = strategy.choose_direction(state)

        self.assertNotEqual(direction, Direction.LEFT, "would enter the sealed 2x2 room")
        self.assertEqual(direction, Direction.RIGHT)

    def test_does_not_repeat_the_self_collision_from_game_0ceb7cf0(self):
        rows = [
            _row(""),
            _row(""),
            _row("  a"),
            _row("  a"),
            _row("  A"),
            _row(""),
            _row(""),
            _row("        *"),
            _row(""),
            _row("            *"),
            _row(""),
            _row(""),
            _row(""),
            _row("           bb"),
            _row("      *    B"),
        ]
        data = {
            "board": "\n".join(rows) + "\n",
            "rows": 15,
            "cols": 15,
            "side": "B",
            "player_1": "Vibora",
            "score_1": 3,
            "player_2": "mibotdos",
            "score_2": 2,
            "turn_token": "t_1",
            "game_id": "g_1",
        }
        state = TurnState.from_event_data(data)

        direction = MonteCarloStrategy(
            max_depth=20, simulations_per_move=20, rng=random.Random(0)
        ).choose_direction(state)

        self.assertNotEqual(direction, Direction.UP, "would crash into our own body at (13, 11)")

    def test_boxed_in_on_all_four_sides_falls_back_without_raising(self):
        rows = [" a ", "aAa", " a "]
        board = Board.parse("\n".join("|" + r + "|" for r in rows))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = MonteCarloStrategy(simulations_per_move=5, rng=random.Random(0)).choose_direction(state)

        self.assertIn(direction, list(Direction))

    def test_no_own_snake_on_board_falls_back_without_raising(self):
        board = Board.parse(_row(""))
        state = TurnState(
            game_id="g_1", turn_token="t_1", board=board, side="A", score_1=0, score_2=0
        )

        direction = MonteCarloStrategy(simulations_per_move=5).choose_direction(state)

        self.assertIn(direction, list(Direction))


if __name__ == "__main__":
    unittest.main()


class RoomiestTest(unittest.TestCase):
    def test_prefers_the_move_that_survives_the_opponents_reply(self):
        # UP leads into a corridor with 200-odd cells beyond it, but the
        # opponent's head sits on its only exit; RIGHT keeps the same room
        # whether or not they take it. This is the shape of five of the
        # eight logged deaths -- see tests/test_tactics.py.
        rows = [
            _row("    a"),
            _row("    aaaaaA"),
            _row("      aa"),
            _row("        B"),
            _row("        b"),
            _row("bbbbbbbbb"),
            _row(""),
            _row(""),
        ]
        context = SafetyContext.for_turn(
            TurnState(
                game_id="g_1", turn_token="t_1", board=Board.parse("\n".join(rows)),
                side="B", score_1=0, score_2=0,
            )
        )

        self.assertGreater(context.space_after(Direction.UP, contested=False), 50)
        self.assertEqual(context.space_after(Direction.UP), 1)
        self.assertEqual(_roomiest(context, context.safe_moves), Direction.RIGHT)


class FoodSeekingMoveTest(unittest.TestCase):
    def test_follows_the_real_path_not_the_straight_line(self):
        # The food is straight down, but a wall of our own body runs
        # between us and it: the only way there is around the right-hand
        # end. Ranking by Manhattan distance walks into the wall instead.
        rows = [
            _row("aaaaaaA"),
            _row("a"),
            _row("a  *"),
            _row(""),
        ]
        context = SafetyContext.for_turn(
            TurnState(
                game_id="g_1", turn_token="t_1", board=Board.parse("\n".join(rows)),
                side="A", score_1=0, score_2=0,
            )
        )

        move = _food_seeking_move(context, context.safe_moves)

        self.assertEqual(move, Direction.DOWN)

    def test_falls_back_to_the_roomiest_move_when_no_food_is_reachable(self):
        rows = [_row("A"), _row(""), _row("")]
        context = SafetyContext.for_turn(
            TurnState(
                game_id="g_1", turn_token="t_1", board=Board.parse("\n".join(rows)),
                side="A", score_1=0, score_2=0,
            )
        )

        move = _food_seeking_move(context, context.safe_moves)

        self.assertEqual(move, _roomiest(context, context.safe_moves))

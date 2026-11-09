import unittest

from bot.cube_strategy import CubeStrategy
from bot.tactics import TacticalStrategy
from game.cube import CubeDirection
from game.state import TurnState
from tests.test_cube import payload

SIZE = (8, 8, 8)
BODY = [(4, 3, 3), (4, 3, 2), (4, 3, 1)]


def state(others=None, body=BODY, **extra) -> TurnState:
    cells = dict(others or {})
    cells.update({cell: "a" for cell in body})
    cells[body[0]] = "A"
    return TurnState.from_event_data(payload(cells, SIZE, body[0], **extra))


class CubeStrategyTest(unittest.TestCase):
    def choose(self, *args, **kwargs):
        return CubeStrategy().choose_play(state(*args, **kwargs))

    def test_it_climbs_to_the_digit_above(self):
        self.assertEqual(self.choose({(2, 3, 3): "1"}).direction, CubeDirection.ASCEND)

    def test_it_descends_to_the_pickup_below(self):
        self.assertEqual(self.choose({(6, 3, 3): "X"}).direction, CubeDirection.DESCEND)

    def test_it_does_not_eat_a_digit_out_of_turn(self):
        play = self.choose({(3, 3, 3): "2", (1, 3, 3): "1"})
        self.assertNotEqual(play.direction, CubeDirection.ASCEND)

    def test_it_does_not_leave_the_cube(self):
        corner = [(0, 0, 0), (0, 0, 1), (0, 0, 2)]
        play = self.choose({}, body=corner)
        self.assertIn(play.direction, {CubeDirection.DOWN, CubeDirection.DESCEND})

    def test_it_goes_round_a_blast_zone(self):
        play = self.choose({(1, 3, 3): "💣", (4, 3, 7): "1"}, score_1=5000)
        self.assertNotEqual(play.direction, CubeDirection.ASCEND)

    def test_it_stays_out_of_a_pocket(self):
        # Straight up is a dead end of one cell, with the prize in plain
        # sight beyond it.
        pocket = {(2, 3, 3): "#", (3, 2, 3): "#", (3, 4, 3): "#", (3, 3, 2): "#", (3, 3, 4): "#"}
        self.assertNotEqual(self.choose(pocket, score_1=9000).direction, CubeDirection.ASCEND)

    def test_it_remembers_what_it_can_no_longer_see(self):
        strategy = CubeStrategy()
        strategy.choose_play(state({(4, 7, 3): "1"}))
        moved = [(3, 3, 3), *BODY[:2]]
        strategy.choose_play(state({(4, 7, 3): "1"}, body=moved))
        aside = [(3, 3, 4), (3, 3, 3), BODY[0]]
        play = strategy.choose_play(state(body=aside))
        self.assertIn(play.direction, {CubeDirection.DOWN, CubeDirection.DESCEND})

    def test_it_forgets_a_finished_game(self):
        strategy = CubeStrategy()
        strategy.choose_direction(state())
        strategy.forget("g")
        self.assertEqual(strategy._memories, {})

    def test_it_shoots_a_long_rival_up_the_column(self):
        rival = {(0, 3, 3): "b", (0, 3, 4): "B", **{(0, 3, col): "b" for col in range(3)}}
        rival.update({(0, row, 0): "b" for row in range(8)})
        rival.update({(0, row, 3): "b" for row in range(4, 8)})
        play = self.choose(rival, score_1=90000, multiplier_1=30)
        self.assertTrue(play.shoot)
        self.assertEqual(play.direction, CubeDirection.ASCEND)

    def test_it_does_not_shoot_an_invincible_rival_or_without_points(self):
        rival = {(0, 3, 3): "b", (0, 3, 4): "b", (0, 3, 5): "b", (0, 3, 6): "b"}
        self.assertFalse(self.choose(rival, score_1=100, multiplier_1=90).shoot)
        self.assertFalse(self.choose(rival, score_1=90000, multiplier_1=90, invincible_2=5).shoot)

    def test_invincible_it_rams_the_rival(self):
        rival = {(3, 3, 3): "b", (3, 3, 4): "b", (3, 3, 5): "b", (3, 3, 6): "b"}
        play = self.choose(rival, multiplier_1=20, invincible_1=30, score_1=100)
        self.assertEqual(play.direction, CubeDirection.ASCEND)

    def test_the_live_bot_hands_a_cube_over(self):
        strategy = TacticalStrategy()
        self.assertEqual(strategy.choose_direction(state({(2, 3, 3): "1"})), CubeDirection.ASCEND)
        strategy.forget("g")


if __name__ == "__main__":
    unittest.main()

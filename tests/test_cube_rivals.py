import unittest

from bot.cube_strategy import CubeStrategy
from game.cube import CubeDirection
from tests.test_cube_strategy import state
from training.cube_rivals import Gunner, Hunter, Stargazer

FAR_BELOW = {(7, 3, 3): "B"}


def direction(strategy, *args, **kwargs):
    return strategy.choose_play(state(*args, **kwargs)).direction


class HunterTest(unittest.TestCase):
    def test_it_goes_towards_the_other_head(self):
        self.assertEqual(direction(Hunter(), FAR_BELOW), CubeDirection.DESCEND)

    def test_it_does_not_run_into_them(self):
        self.assertNotEqual(direction(Hunter(), {(5, 3, 3): "B"}), CubeDirection.DESCEND)

    def test_with_nobody_in_sight_it_still_eats(self):
        self.assertEqual(direction(Hunter(), {(2, 3, 3): "1"}), CubeDirection.ASCEND)


class GunnerTest(unittest.TestCase):
    RIVAL = {(1, 3, 3): "b", (0, 3, 3): "B", **{(1, 3, col): "b" for col in range(3)}}

    def test_it_takes_a_shot_the_bot_would_not(self):
        points = {"score_1": 20000, "multiplier_1": 15}
        self.assertFalse(CubeStrategy().choose_play(state(self.RIVAL, **points)).shoot)
        play = Gunner().choose_play(state(self.RIVAL, **points))
        self.assertTrue(play.shoot)
        self.assertEqual(play.direction, CubeDirection.ASCEND)

    def test_it_steps_into_line(self):
        # Their head is one level down and four columns over: descending
        # puts it in the same row and level as ours.
        self.assertEqual(direction(Gunner(), {(5, 3, 7): "B"}), CubeDirection.DESCEND)


class StargazerTest(unittest.TestCase):
    def test_it_prefers_a_star_to_a_pickup(self):
        prizes = {(1, 3, 3): "⭐", (7, 3, 3): "X"}
        late = {"remaining_moves": 20}
        self.assertEqual(direction(CubeStrategy(), prizes, **late), CubeDirection.DESCEND)
        self.assertEqual(direction(Stargazer(), prizes, **late), CubeDirection.ASCEND)

    def test_it_only_chases_while_invincible(self):
        self.assertEqual(direction(Stargazer(), FAR_BELOW, invincible_1=30), CubeDirection.DESCEND)

    def test_invincible_it_rams(self):
        self.assertEqual(direction(Stargazer(), {(5, 3, 3): "B"}, invincible_1=30), CubeDirection.DESCEND)


if __name__ == "__main__":
    unittest.main()

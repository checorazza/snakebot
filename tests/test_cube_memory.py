import unittest

from game.cube_memory import RIVAL_MEMORY, WALL_MEMORY, CubeMemory
from game.state import TurnState
from tests.test_cube import payload

SIZE = (8, 8, 8)
BODY = [(4, 1, 2), (4, 1, 1), (4, 1, 0)]


def watch(memory, body, others=None, **extra):
    """One turn seen by `memory`, with our snake on `body`."""
    cells = dict(others or {})
    cells.update({cell: "a" for cell in body})
    cells[body[0]] = "A"
    memory.observe(TurnState.from_event_data(payload(cells, SIZE, body[0], **extra)))
    return memory


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.memory = CubeMemory("A")

    def test_food_is_remembered_after_it_leaves_the_planes(self):
        watch(self.memory, BODY, {(4, 5, 5): "3"})
        watch(self.memory, [(3, 1, 2), *BODY[:2]], {(4, 5, 5): "3"})
        self.assertEqual(self.memory.items[(4, 5, 5)], "3")

    def test_food_that_is_gone_when_looked_at_is_forgotten(self):
        watch(self.memory, BODY, {(4, 5, 5): "X"})
        watch(self.memory, [(4, 2, 2), *BODY[:2]])
        self.assertNotIn((4, 5, 5), self.memory.items)

    def test_the_body_is_followed_off_the_planes(self):
        watch(self.memory, BODY)
        watch(self.memory, [(3, 1, 2), *BODY[:2]])
        watch(self.memory, [(3, 2, 2), (3, 1, 2), BODY[0]])
        self.assertEqual(self.memory.body, [(3, 2, 2), (3, 1, 2), BODY[0]])

    def test_eating_grows_the_body_and_moves_the_digit_on(self):
        watch(self.memory, BODY, {(4, 1, 3): "1", (4, 6, 6): "1"})
        watch(self.memory, [(4, 1, 3), *BODY])
        self.assertEqual(len(self.memory.body), 4)
        self.assertEqual(self.memory.wanted, 2)
        self.assertNotIn((4, 6, 6), self.memory.items)

    def test_a_pickup_does_not_grow(self):
        watch(self.memory, BODY, {(4, 1, 3): "X"})
        watch(self.memory, [(4, 1, 3), *BODY[:2]])
        self.assertEqual(len(self.memory.body), 3)

    def test_a_body_cut_by_a_shot_is_cut_here_too(self):
        watch(self.memory, BODY)
        watch(self.memory, [(4, 1, 3), BODY[0]])
        self.assertEqual(self.memory.body, [(4, 1, 3), BODY[0]])

    def test_the_rivals_bite_is_read_off_their_score(self):
        watch(self.memory, BODY)
        watch(self.memory, [(4, 1, 3), *BODY[:2]], score_2=100)
        self.assertEqual(self.memory.wanted, 2)

    def test_a_digit_outside_the_window_moves_it(self):
        watch(self.memory, BODY, {(4, 5, 5): "7"})
        self.assertEqual(self.memory.wanted, 3)

    def test_standing_still_is_a_crash(self):
        watch(self.memory, BODY)
        watch(self.memory, BODY)
        self.assertEqual(self.memory.crashes, 1)

    def test_standing_still_on_purpose_is_not(self):
        watch(self.memory, BODY)
        self.memory.stood_still_on_purpose = True
        watch(self.memory, BODY)
        self.assertEqual(self.memory.crashes, 0)

    def test_an_inverted_snake_is_still_ours(self):
        cells = {BODY[0]: "a", BODY[1]: "A", BODY[2]: "A"}
        self.memory.observe(TurnState.from_event_data(payload(cells, SIZE, BODY[0], invincible_1=9)))
        self.assertEqual(self.memory.body, BODY)

    def test_walls_and_the_rival_expire(self):
        watch(self.memory, BODY, {(4, 6, 6): "#", (4, 7, 7): "B"})
        self.assertEqual(self.memory.rival_near(), ((4, 7, 7), 0))
        for turn in range(1, RIVAL_MEMORY + 1):
            body = [(3 - turn % 2, 1, 2), (4, 1, 2)]
            watch(self.memory, body)
            self.assertEqual((4, 6, 6) in self.memory.walls, turn < WALL_MEMORY)
        self.assertEqual(self.memory.rival, {})
        self.assertIsNone(self.memory.rival_near())

    def test_bombs_go_when_set_off_and_at_the_end(self):
        watch(self.memory, BODY, {(4, 1, 5): "💣", (4, 6, 6): "🧨"})
        self.assertEqual(len(self.memory.bombs()), 2)
        self.assertIn((2, 1, 5), self.memory.blast_zone())
        watch(self.memory, [(4, 1, 3), *BODY[:2]], {(4, 1, 5): "💣", (4, 6, 6): "🧨"})
        self.assertEqual(set(self.memory.bombs()), {(4, 6, 6)})
        watch(self.memory, [(4, 2, 3), *BODY[:2]], remaining_moves=90)
        self.assertEqual(self.memory.bombs(), {})

    def test_food_vouches_for_the_ground_around_it(self):
        watch(self.memory, BODY, {(4, 5, 5): "3"})
        no_big, none = self.memory.bomb_free()
        self.assertIn((6, 6, 6), no_big)
        self.assertNotIn((6, 6, 6), none)
        self.assertIn((5, 6, 6), none)


if __name__ == "__main__":
    unittest.main()

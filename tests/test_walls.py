"""The `#` wall's geometry and its countdown.

The shrink direction is the thing to get right and the thing I got
backwards first: a wall shrinks from its *ends* toward the centre, so the
tips go first and the middle cell is the last to leave. Written the other
way round, `shrunk` deleted the middle of the wall and kept the tips.
"""
import unittest

from game.walls import (
    MAX_WALL,
    WALL_PENALTY,
    centre,
    is_vertical,
    lifetimes,
    passable_after,
    remaining_rounds,
    shrunk,
    still_walled,
)


def _horizontal(row: int, first: int, length: int) -> frozenset:
    return frozenset((row, first + i) for i in range(length))


def _vertical(col: int, first: int, length: int) -> frozenset:
    return frozenset((first + i, col) for i in range(length))


class ShapeTest(unittest.TestCase):
    def test_a_row_of_cells_is_horizontal(self):
        self.assertFalse(is_vertical(_horizontal(3, 4, 5)))

    def test_a_column_of_cells_is_vertical(self):
        self.assertTrue(is_vertical(_vertical(5, 1, 3)))

    def test_the_centre_is_the_middle_cell(self):
        self.assertEqual(centre(_horizontal(3, 4, 5)), (3, 6))
        self.assertEqual(centre(_vertical(5, 1, 3)), (2, 5))

    def test_a_single_cell_is_its_own_centre(self):
        self.assertEqual(centre(frozenset({(7, 7)})), (7, 7))

    def test_no_wall_has_no_centre(self):
        self.assertIsNone(centre(frozenset()))


class LifetimeTest(unittest.TestCase):
    def test_the_tips_go_first_and_the_centre_lasts_longest(self):
        wall = _horizontal(3, 4, 5)

        self.assertEqual(
            dict(sorted(lifetimes(wall).items())),
            {(3, 4): 0, (3, 5): 1, (3, 6): 2, (3, 7): 1, (3, 8): 0},
        )

    def test_the_longest_wall_lives_five_more_rounds_at_its_centre(self):
        wall = _vertical(5, 0, MAX_WALL)

        self.assertEqual(max(lifetimes(wall).values()), (MAX_WALL - 1) // 2)

    def test_a_cell_that_is_not_wall_is_already_clear(self):
        self.assertEqual(remaining_rounds(_horizontal(3, 4, 5), (9, 9)), 0)

    def test_lifetimes_work_the_same_vertically(self):
        wall = _vertical(2, 6, 3)

        self.assertEqual(
            dict(sorted(lifetimes(wall).items())),
            {(6, 2): 0, (7, 2): 1, (8, 2): 0},
        )


class ShrinkTest(unittest.TestCase):
    def test_one_round_takes_a_cell_off_each_end(self):
        self.assertEqual(shrunk(_horizontal(3, 4, 5)), _horizontal(3, 5, 3))

    def test_it_walks_down_to_nothing_by_odd_lengths(self):
        wall = _horizontal(0, 0, 7)
        seen = []
        while wall:
            seen.append(len(wall))
            wall = shrunk(wall)

        self.assertEqual(seen, [7, 5, 3, 1])

    def test_a_single_cell_is_gone_next_round(self):
        self.assertEqual(shrunk(frozenset({(2, 2)})), frozenset())

    def test_still_walled_skips_ahead_the_same_way_as_repeating(self):
        wall = _vertical(4, 0, MAX_WALL)
        once = shrunk(shrunk(shrunk(wall)))

        self.assertEqual(still_walled(wall, 3), once)


class PassableTest(unittest.TestCase):
    """What the search asks: will this cell be clear when I get there?"""

    def test_the_move_about_to_be_made_still_meets_the_whole_wall(self):
        wall = _horizontal(3, 4, 5)

        self.assertFalse(any(passable_after(wall, cell, 0) for cell in wall))

    def test_a_tip_is_clear_one_round_later(self):
        self.assertTrue(passable_after(_horizontal(3, 4, 5), (3, 4), 1))

    def test_the_centre_is_not_clear_until_the_wall_is_gone(self):
        wall = _horizontal(3, 4, 5)

        self.assertFalse(passable_after(wall, (3, 6), 2))
        self.assertTrue(passable_after(wall, (3, 6), 3))

    def test_an_empty_cell_is_passable_at_once(self):
        self.assertTrue(passable_after(_horizontal(3, 4, 5), (0, 0), 1))


class PenaltyTest(unittest.TestCase):
    def test_butting_the_wall_costs_the_same_as_a_wrong_digit(self):
        from game.sequence import WRONG_DIGIT

        self.assertEqual(WALL_PENALTY, WRONG_DIGIT)


if __name__ == "__main__":
    unittest.main()

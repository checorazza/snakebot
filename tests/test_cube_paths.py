import unittest

from game.cube import CubeDirection
from game.cube_paths import DIRECTIONS, neighbours, paths_from, room

SIZE = (3, 3, 3)
CENTRE = (1, 1, 1)


def starts(paths, cell) -> set:
    return {way for index, way in enumerate(DIRECTIONS) if paths.starts_with(cell, index)}


class PathsTest(unittest.TestCase):
    def test_open_space_is_manhattan(self):
        paths = paths_from(CENTRE, SIZE, set())
        self.assertEqual(len(paths.distance), 27)
        self.assertEqual(paths.distance[(0, 0, 0)], 3)

    def test_every_shortest_first_move_is_reported(self):
        paths = paths_from(CENTRE, SIZE, set())
        self.assertEqual(starts(paths, (0, 0, 1)), {CubeDirection.ASCEND, CubeDirection.UP})

    def test_it_goes_over_a_wall(self):
        wall = {(1, row, 1) for row in range(3)}
        paths = paths_from((1, 1, 0), SIZE, wall)
        self.assertEqual(paths.distance[(1, 1, 2)], 4)
        self.assertEqual(starts(paths, (1, 1, 2)), {CubeDirection.ASCEND, CubeDirection.DESCEND})

    def test_a_sealed_cell_is_unreachable(self):
        paths = paths_from((2, 2, 2), SIZE, set(neighbours((0, 0, 0), SIZE)))
        self.assertNotIn((0, 0, 0), paths.distance)
        self.assertEqual(starts(paths, (0, 0, 0)), set())

    def test_room_stops_counting_when_there_is_enough(self):
        self.assertEqual(room(CENTRE, SIZE, set(), 10), 10)
        self.assertEqual(room((0, 0, 0), SIZE, set(neighbours((0, 0, 0), SIZE)), 10), 1)


if __name__ == "__main__":
    unittest.main()

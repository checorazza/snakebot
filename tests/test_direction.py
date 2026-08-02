import unittest

from game.direction import Direction


class DirectionTest(unittest.TestCase):
    def test_opposite_pairs(self):
        self.assertEqual(Direction.UP.opposite, Direction.DOWN)
        self.assertEqual(Direction.DOWN.opposite, Direction.UP)
        self.assertEqual(Direction.LEFT.opposite, Direction.RIGHT)
        self.assertEqual(Direction.RIGHT.opposite, Direction.LEFT)


if __name__ == "__main__":
    unittest.main()

import unittest

from game.board import Board
from game.snake import opponent_snake, own_snake


class SnakeTest(unittest.TestCase):
    def setUp(self):
        # Side A ('A' head, 'a' body) top-left, side B ('B' head, 'b' body)
        # bottom-right, matching the real board layout from match logs.
        self.board = Board.parse(
            "|aaA  |\n"
            "|     |\n"
            "|     |\n"
            "|     |\n"
            "|  Bbb|\n"
        )

    def test_own_snake_head_and_body(self):
        me = own_snake(self.board, "B")
        self.assertEqual(me.head, (4, 2))
        self.assertEqual(me.occupied, {(4, 2), (4, 3), (4, 4)})

    def test_opponent_snake_is_the_other_side(self):
        opponent = opponent_snake(self.board, "B")
        self.assertEqual(opponent.head, (0, 2))
        self.assertEqual(opponent.occupied, {(0, 0), (0, 1), (0, 2)})

    def test_missing_snake_returns_none(self):
        empty_board = Board.parse("|   |\n|   |")
        self.assertIsNone(own_snake(empty_board, "A"))


if __name__ == "__main__":
    unittest.main()

import unittest

from game.bodies import Body, order_body


class OrderBodyTest(unittest.TestCase):
    def test_a_straight_body_orders_head_to_tail(self):
        body = order_body((0, 2), frozenset({(0, 0), (0, 1), (0, 2)}))

        self.assertEqual(body.cells, ((0, 2), (0, 1), (0, 0)))
        self.assertTrue(body.ordered)

    def test_a_bend_is_still_forced_and_so_still_trusted(self):
        body = order_body((0, 0), frozenset({(0, 0), (1, 0), (1, 1)}))

        self.assertEqual(body.cells, ((0, 0), (1, 0), (1, 1)))
        self.assertTrue(body.ordered)

    def test_a_lone_head_is_trivially_ordered(self):
        body = order_body((3, 3), frozenset({(3, 3)}))

        self.assertEqual(body.cells, ((3, 3),))
        self.assertTrue(body.ordered)

    def test_a_body_running_alongside_itself_is_not_trusted(self):
        # A U-turn: the two arms touch, so from (0, 0) the walk can step
        # to (1, 0) or (0, 1) and has no way to tell which is the tail.
        occupied = frozenset({(0, 0), (0, 1), (1, 1), (1, 0)})

        body = order_body((0, 0), occupied)

        self.assertFalse(body.ordered)
        self.assertEqual(frozenset(body.cells), occupied)

    def test_every_cell_survives_even_when_the_order_is_a_guess(self):
        occupied = frozenset({(0, 0), (0, 1), (1, 1), (1, 0), (2, 0), (2, 1)})

        body = order_body((0, 0), occupied)

        self.assertFalse(body.ordered)
        self.assertEqual(len(body), len(occupied))
        self.assertEqual(frozenset(body.cells), occupied)


class SteppedTest(unittest.TestCase):
    def test_an_ordinary_move_releases_the_tail(self):
        body = Body(((0, 1), (0, 0)), ordered=True)

        moved = body.stepped((0, 2), ate=False)

        self.assertEqual(moved.cells, ((0, 2), (0, 1)))
        self.assertEqual(len(moved), 2)

    def test_eating_keeps_the_tail_and_grows(self):
        body = Body(((0, 1), (0, 0)), ordered=True)

        moved = body.stepped((0, 2), ate=True)

        self.assertEqual(moved.cells, ((0, 2), (0, 1), (0, 0)))

    def test_an_unordered_body_holds_every_cell_rather_than_guess(self):
        body = Body(((0, 1), (0, 0)), ordered=False)

        moved = body.stepped((0, 2), ate=False)

        self.assertEqual(moved.cells, ((0, 2), (0, 1), (0, 0)))
        self.assertFalse(moved.ordered)

    def test_head_and_length_read_off_the_cells(self):
        body = Body(((4, 4), (4, 3)), ordered=True)

        self.assertEqual(body.head, (4, 4))
        self.assertEqual(len(body), 2)
        self.assertEqual(list(body), [(4, 4), (4, 3)])


if __name__ == "__main__":
    unittest.main()

"""Planning a run of bites -- see game/chain.py.

A wrong bite costs 500 and still advances the cycle, so paying it once to
reach a digit the board actually holds is the ordinary way to score.
"""
import unittest

from game.chain import Chain, best_chain


def _reach(*cells) -> dict:
    """Distances from a head sitting at (0, 0), by row-major position."""
    return {cell: cell[0] + cell[1] for cell in cells}


class BestChainTest(unittest.TestCase):
    def test_the_digit_we_want_is_taken_on_its_own(self):
        digits = {(0, 3): 5}

        chain = best_chain(digits, wanted=5, reach=_reach((0, 3)))

        self.assertEqual(chain.cells, ((0, 3),))
        self.assertGreater(chain.value, 0)

    def test_paying_five_hundred_is_worth_it_to_reach_a_nine(self):
        # We want a 2. Eating the 8 costs 500 and makes the 9 ours.
        digits = {(0, 1): 8, (0, 2): 9}

        chain = best_chain(digits, wanted=2, reach=_reach((0, 1), (0, 2)))

        self.assertEqual(chain.cells, ((0, 1), (0, 2)))
        self.assertGreater(chain.value, 0)

    def test_a_bite_that_leads_nowhere_is_declined(self):
        # A lone 7 with no 8 anywhere: 500 points for nothing.
        digits = {(0, 4): 7}

        self.assertIsNone(best_chain(digits, wanted=1, reach=_reach((0, 4))))

    def test_an_empty_board_has_no_chain(self):
        self.assertIsNone(best_chain({}, wanted=1, reach={}))

    def test_food_we_cannot_reach_is_not_planned_around(self):
        digits = {(0, 1): 1, (9, 9): 2}

        chain = best_chain(digits, wanted=1, reach=_reach((0, 1)))

        self.assertEqual(chain.cells, ((0, 1),))

    def test_the_run_follows_the_cycle_upward_one_digit_at_a_time(self):
        digits = {(0, 1): 3, (0, 2): 4, (0, 3): 5, (0, 5): 9}

        chain = best_chain(digits, wanted=3, reach=_reach((0, 1), (0, 2), (0, 3), (0, 5)))

        self.assertEqual(chain.cells, ((0, 1), (0, 2), (0, 3)))

    def test_a_run_wraps_from_nine_round_to_one(self):
        digits = {(0, 1): 9, (0, 2): 1}

        chain = best_chain(digits, wanted=9, reach=_reach((0, 1), (0, 2)))

        self.assertEqual(chain.cells, ((0, 1), (0, 2)))

    def test_a_free_run_beats_the_same_run_with_an_entry_fee(self):
        board, reach = {(0, 1): 8, (0, 2): 9}, _reach((0, 1), (0, 2))
        free = best_chain(board, wanted=8, reach=reach)
        paid = best_chain(board, wanted=1, reach=reach)

        self.assertGreater(free.value, paid.value)
        self.assertGreater(paid.value, 0)  # still worth the 500

    def test_an_entry_fee_that_only_buys_its_money_back_is_declined(self):
        # Pay 500 for a 5: the 500 goes out now and comes back later, and
        # later is worth less, so it is not a plan.
        chain = best_chain({(0, 1): 4, (0, 2): 5}, wanted=9, reach=_reach((0, 1), (0, 2)))

        self.assertIsNone(chain)

    def test_a_nearer_run_beats_an_identical_far_one(self):
        near = best_chain({(0, 1): 1}, wanted=1, reach=_reach((0, 1)))
        far = best_chain({(0, 9): 1}, wanted=1, reach=_reach((0, 9)))

        self.assertGreater(near.value, far.value)

    def test_the_same_piece_is_never_eaten_twice(self):
        # A single 5 cannot be both the 5 and the 6 of a run.
        digits = {(0, 1): 5}

        chain = best_chain(digits, wanted=5, reach=_reach((0, 1)))

        self.assertEqual(len(chain.cells), len(set(chain.cells)))


class ChainTest(unittest.TestCase):
    def test_the_target_is_the_bite_to_head_for(self):
        chain = Chain(cells=((1, 2), (3, 4)), value=10.0)

        self.assertEqual(chain.target, (1, 2))


if __name__ == "__main__":
    unittest.main()

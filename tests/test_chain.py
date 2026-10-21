"""Planning a run of bites as a race -- see game/chain.py.

Only the right digit moves the cycle, so a run has to open on the digit
we already want; every link after it is a correct bite, and every link is
one the opponent would not have got to first.
"""
import unittest

from game.chain import (
    EARLY_ARRIVAL_CREDIT,
    RACE_SOFTNESS,
    Chain,
    _Bite,
    _Runner,
    _win_probability,
    best_chain,
)


def _reach(*cells) -> dict:
    """Distances from a head sitting at (0, 0), by row-major position."""
    return {cell: cell[0] + cell[1] for cell in cells}


def _reach_from(head: tuple, *cells) -> dict:
    """Manhattan distances from `head` to each of `cells`."""
    return {cell: abs(cell[0] - head[0]) + abs(cell[1] - head[1]) for cell in cells}


class BestChainTest(unittest.TestCase):
    def test_the_digit_we_want_is_taken_on_its_own(self):
        digits = {(0, 3): 5}

        chain = best_chain(digits, wanted=5, reach=_reach((0, 3)))

        self.assertEqual(chain.cells, ((0, 3),))
        self.assertGreater(chain.value, 0)

    def test_a_run_opens_on_the_digit_we_want_and_climbs_from_there(self):
        digits = {(0, 1): 8, (0, 2): 9}

        chain = best_chain(digits, wanted=8, reach=_reach((0, 1), (0, 2)))

        self.assertEqual(chain.cells, ((0, 1), (0, 2)))
        self.assertGreater(chain.value, 0)

    def test_there_is_no_buying_your_way_into_a_run(self):
        # An 8 and a 9 sitting together are worth nothing while we want a
        # 2: taking the 8 is a 500-point fine that moves nothing.
        digits = {(0, 1): 8, (0, 2): 9}

        self.assertIsNone(best_chain(digits, wanted=2, reach=_reach((0, 1), (0, 2))))

    def test_a_digit_that_is_not_ours_is_never_a_run(self):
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

    def test_a_longer_run_is_worth_more_than_a_shorter_one(self):
        reach = _reach((0, 1), (0, 2), (0, 3))
        short = best_chain({(0, 1): 4, (0, 2): 5}, wanted=4, reach=reach)
        long_ = best_chain({(0, 1): 4, (0, 2): 5, (0, 3): 6}, wanted=4, reach=reach)

        self.assertGreater(long_.value, short.value)

    def test_a_run_is_never_worth_less_than_nothing(self):
        # Every bite in a run is the digit it wanted, so a run only ever
        # pays -- there is no fine anywhere in it.
        chain = best_chain({(0, 1): 1}, wanted=1, reach=_reach((0, 1)))

        self.assertGreater(chain.value, 0)

    def test_a_nearer_run_beats_an_identical_far_one(self):
        near = best_chain({(0, 1): 1}, wanted=1, reach=_reach((0, 1)))
        far = best_chain({(0, 9): 1}, wanted=1, reach=_reach((0, 9)))

        self.assertGreater(near.value, far.value)

    def test_the_same_piece_is_never_eaten_twice(self):
        # A single 5 cannot be both the 5 and the 6 of a run.
        digits = {(0, 1): 5}

        chain = best_chain(digits, wanted=5, reach=_reach((0, 1)))

        self.assertEqual(len(chain.cells), len(set(chain.cells)))


class RaceTest(unittest.TestCase):
    """The cycle is shared, so every digit is a race: the chain holds the
    bites we get to first, and a digit the opponent will beat us to is
    worth nothing however near it is -- what it is worth is being first
    to the one after it, which is already on the board."""

    def test_a_digit_the_opponent_is_much_nearer_to_is_not_ours(self):
        digits = {(0, 8): 4, (0, 2): 5}
        ours = _reach((0, 8), (0, 2))                 # 8 steps to the 4, 2 to the 5
        theirs = _reach_from((0, 9), (0, 8), (0, 2))  # 1 step to the 4

        chain = best_chain(digits, wanted=4, reach=ours, their_reach=theirs)

        self.assertEqual(chain.cells, ((0, 2),))
        self.assertEqual(chain.target, (0, 2))

    def test_the_lost_digit_still_pays_a_little_for_closing_in(self):
        # Real opponents hesitate: two steps behind is not nothing, and
        # one step behind is worth more than two.
        digits = {(0, 3): 4}
        theirs = _reach_from((0, 4), (0, 3))  # they are one step away
        two_behind = best_chain(digits, 4, _reach_from((0, 0), (0, 3)), their_reach=theirs)
        one_behind = best_chain(digits, 4, _reach_from((0, 1), (0, 3)), their_reach=theirs)

        self.assertGreater(two_behind.value, 0.0)
        self.assertGreater(one_behind.value, two_behind.value)

    def test_a_dead_heat_goes_to_the_opponent(self):
        # The position is judged with them to move, so level is behind.
        digits = {(0, 3): 4}
        ours = _reach_from((0, 0), (0, 3))
        theirs = _reach_from((0, 6), (0, 3))
        alone = best_chain(digits, 4, ours)
        contested = best_chain(digits, 4, ours, their_reach=theirs)

        self.assertEqual(contested.cells, ())
        self.assertLess(contested.value, alone.value / 2)

    def test_being_a_step_ahead_reads_as_ours(self):
        digits = {(0, 3): 4}
        ours = _reach_from((0, 0), (0, 3))
        theirs = _reach_from((0, 7), (0, 3))
        alone = best_chain(digits, 4, ours)
        contested = best_chain(digits, 4, ours, their_reach=theirs)

        self.assertEqual(contested.cells, ((0, 3),))
        self.assertGreater(contested.value, alone.value / 2)

    def test_the_next_digit_becomes_edible_only_once_the_first_is_taken(self):
        # We stand beside the 5 but the opponent needs six moves to reach
        # the 4, so the 5 is worth less than a bite we could take now.
        digits = {(5, 5): 4, (0, 1): 5}
        ours = _reach((0, 1), (5, 5))
        theirs = _reach_from((5, 11), (5, 5), (0, 1))
        waiting = best_chain(digits, 4, ours, their_reach=theirs)
        prompt = best_chain({(0, 1): 5}, 5, _reach((0, 1)))

        self.assertEqual(waiting.cells, ((0, 1),))
        self.assertLess(waiting.value, prompt.value)

    def test_arriving_early_beside_the_next_digit_earns_nothing_extra(self):
        # The opponent will take the 4 in six moves whatever we do, so the
        # 5 can't be bitten before turn seven from two steps off or from
        # four. Paying for the early arrival sent the bot to wait beside
        # the next digit instead of racing for this one -- see
        # game/chain.py.
        theirs = _reach_from((5, 11), (5, 5), (0, 2))
        near = best_chain({(5, 5): 4, (0, 2): 5}, 4, _reach((0, 2), (5, 5)), their_reach=theirs)
        far = best_chain({(5, 5): 4, (0, 4): 5}, 4, _reach((0, 4), (5, 5)),
                         their_reach=_reach_from((5, 11), (5, 5), (0, 4)))

        self.assertAlmostEqual(near.value, far.value)

    def test_after_their_bite_a_dead_heat_for_the_next_digit_is_ours(self):
        # They take the 4 on the far side; we and they then both need one
        # step to the 5 -- but we are already waiting beside it while they
        # are still on the 4, so it is ours.
        digits = {(9, 9): 4, (0, 1): 5}
        ours = _reach((0, 1), (9, 9))
        theirs = _reach_from((9, 8), (9, 9), (0, 1))
        theirs[(0, 1)] = 1  # pretend the 5 is a single step from the 4 for them

        chain = best_chain(digits, 4, ours, their_reach=theirs)

        self.assertEqual(chain.cells, ((0, 1),))

    def test_an_opponent_who_cannot_reach_the_digit_is_no_race(self):
        digits = {(0, 3): 4}
        ours = _reach((0, 3))

        self.assertEqual(
            best_chain(digits, 4, ours, their_reach={}).value,
            best_chain(digits, 4, ours).value,
        )

    def test_the_target_is_the_edible_digit_when_we_are_expected_to_win_nothing(self):
        digits = {(0, 3): 4}
        ours = _reach((0, 3))
        theirs = _reach_from((0, 4), (0, 3))

        chain = best_chain(digits, 4, ours, their_reach=theirs)

        self.assertEqual(chain.cells, ())
        self.assertEqual(chain.target, (0, 3))

    def test_a_reachable_later_digit_keeps_food_in_play_when_the_first_is_walled_off(self):
        digits = {(0, 3): 4, (0, 1): 5}

        chain = best_chain(digits, 4, _reach((0, 1)))

        self.assertIsNotNone(chain)
        self.assertEqual(chain.target, (0, 1))


class RaceSoftnessTest(unittest.TestCase):
    """How sharply the first digit's race reads. 0.7 shipped through v7
    and was fitted on 12-20 boards; v8's 20-30 boards put most races far
    enough apart that it saturates, and a saturated probability gives
    the search nothing to steer by."""

    def _odds(self, margin: int, softness: float) -> float:
        # Their arrival `margin` turns after ours.
        return _win_probability(_Bite(10, (0, 0)), _Bite(10 + margin, (0, 0)), softness)

    def test_a_step_nearer_still_moves_the_odds_four_turns_out(self):
        # The property the shipped value has to have: 60 of the 99 races
        # in the logged v8 matches started four or more turns apart.
        for margin in (-6, -4, 4, 6):
            gained = self._odds(margin + 1, RACE_SOFTNESS) - self._odds(margin, RACE_SOFTNESS)

            self.assertGreater(gained, 0.02, f"margin {margin}")

    def test_the_old_value_was_flat_out_there(self):
        # Why it was changed, kept as the contrast: at 0.7 a whole step
        # is worth half a percent at four turns and nothing at six.
        self.assertLess(self._odds(-3, 0.7) - self._odds(-4, 0.7), 0.01)
        self.assertLess(self._odds(7, 0.7) - self._odds(6, 0.7), 0.001)

    def test_it_is_still_a_race_and_not_a_coin_flip(self):
        # Softer must not mean indifferent: a big lead still reads as a
        # big lead.
        self.assertGreater(self._odds(6, RACE_SOFTNESS), 0.85)
        self.assertLess(self._odds(-6, RACE_SOFTNESS), 0.15)

    def test_a_dead_heat_reads_a_shade_against_us(self):
        # The position is judged with the opponent to move, which is what
        # the -0.5 in the margin is for. That part did not change.
        self.assertLess(self._odds(0, RACE_SOFTNESS), 0.5)

    def test_being_ahead_always_beats_being_behind(self):
        odds = [self._odds(m, RACE_SOFTNESS) for m in range(-8, 9)]

        self.assertEqual(odds, sorted(odds))

    def test_the_search_can_be_handed_a_different_one(self):
        sharp = self._odds(4, 0.7)
        soft = self._odds(4, 2.5)

        self.assertNotAlmostEqual(sharp, soft)


class EarlyArrivalCreditTest(unittest.TestCase):
    """Being nearer to a digit that is not yet edible. Worth nothing as
    shipped, which is the whole reason the bot does not position for the
    next digit -- and a recorded failure when it was worth something.
    See the note on `EARLY_ARRIVAL_CREDIT`."""

    def _arrival(self, steps: int, edible_from: int, credit: float) -> float:
        runner = _Runner({(0, steps): steps})
        return runner.earliest([(0, steps)], edible_from, early_credit=credit).turn

    def test_off_by_default(self):
        self.assertEqual(EARLY_ARRIVAL_CREDIT, 0.0)

    def test_with_it_off_arriving_early_is_worth_nothing(self):
        # Two steps away and ten steps away land on the same turn, which
        # is why stepping toward the next digit changes no value.
        near = self._arrival(2, edible_from=20, credit=0.0)
        far = self._arrival(10, edible_from=20, credit=0.0)

        self.assertEqual(near, far)

    def test_with_it_on_being_nearer_counts_for_something(self):
        near = self._arrival(2, edible_from=20, credit=0.25)
        far = self._arrival(10, edible_from=20, credit=0.25)

        self.assertLess(near, far)

    def test_but_only_a_fraction_of_the_wait(self):
        # Eight steps of waiting handed back at a quarter is two turns,
        # not eight: a nudge, not a magnet.
        waited = self._arrival(2, edible_from=10, credit=0.25)

        self.assertAlmostEqual(waited, 11 - 0.25 * 9)

    def test_it_never_beats_actually_being_able_to_bite(self):
        # A digit we can take now still reads sooner than one we would
        # wait for, whatever the credit.
        now = self._arrival(3, edible_from=0, credit=0.25)
        later = self._arrival(1, edible_from=20, credit=0.25)

        self.assertLess(now, later)

    def test_arriving_after_it_is_edible_is_unaffected(self):
        # No wait, nothing to hand back.
        for credit in (0.0, 0.25, 1.0):
            self.assertEqual(self._arrival(30, edible_from=5, credit=credit), 30)

    def test_the_search_can_be_handed_one(self):
        reach = _reach((0, 1), (0, 2))
        digits = {(0, 1): 1, (0, 2): 2}
        off = best_chain(digits, 1, reach, early_credit=0.0)
        on = best_chain(digits, 1, reach, early_credit=0.25)

        self.assertIsNotNone(off)
        self.assertIsNotNone(on)


class StallingOpponentTest(unittest.TestCase):
    """An opponent who has sat beside the digit for turns on end is
    expected to keep sitting -- see game/hesitation.py -- and the race
    for it is open again. Only for that digit: once it is gone the window
    moves and they are assumed to race."""

    # The 4 is the prize: three steps from us, one from them. The 5 is far
    # from both, so whoever loses the 4 gets little consolation.
    DIGITS = {(0, 3): 4, (9, 9): 5}
    OURS = _reach_from((0, 0), (0, 3), (9, 9))
    THEIRS = _reach_from((0, 4), (0, 3), (9, 9))

    def test_without_stalling_the_digit_beside_them_is_theirs(self):
        chain = best_chain(self.DIGITS, 4, self.OURS, their_reach=self.THEIRS)

        self.assertNotIn((0, 3), chain.cells)

    def test_enough_stalling_makes_it_ours(self):
        chain = best_chain(self.DIGITS, 4, self.OURS, their_reach=self.THEIRS, their_delay=6)

        self.assertEqual(chain.cells[0], (0, 3))

    def test_more_stalling_is_worth_more(self):
        values = [
            best_chain(self.DIGITS, 4, self.OURS, their_reach=self.THEIRS, their_delay=d).value
            for d in (0, 2, 4, 8)
        ]

        self.assertEqual(values, sorted(values))

    def test_the_stalling_carries_to_the_digits_after(self):
        # They are one step from the 4 and we are three; the 5 is two
        # steps beyond the 4 for both of us. Stalled long enough, they
        # lose the 4 to us -- and, still stalling, the 5 as well.
        digits = {(0, 3): 4, (0, 5): 5}
        ours = _reach_from((0, 0), (0, 3), (0, 5))
        theirs = _reach_from((0, 4), (0, 3), (0, 5))

        chain = best_chain(digits, 4, ours, their_reach=theirs, their_delay=8)

        self.assertEqual(chain.cells, ((0, 3), (0, 5)))

    def test_taking_the_digit_beats_standing_beside_it_however_long_they_stall(self):
        # The trap: while the digit is on the board the run is priced with
        # the opponent stalled, and if they were assumed to race again the
        # moment we took it, the promise would outweigh the bite.
        digits = {(0, 1): 4, (0, 9): 5, (9, 9): 6}
        theirs = _reach_from((0, 2), (0, 1), (0, 9), (9, 9))
        beside = best_chain(digits, 4, _reach_from((0, 0), *digits), their_reach=theirs, their_delay=30)
        taken = best_chain({(0, 9): 5, (9, 9): 6}, 5, _reach_from((0, 1), (0, 9), (9, 9)),
                           their_reach=theirs, their_delay=30)

        self.assertGreater(400 + taken.value, beside.value)


class TempoTest(unittest.TestCase):
    """While the opponent stalls nothing is happening on the board, and
    the discount that stands for what else the time could earn eases
    towards face value -- see game/chain.py."""

    # A lone far 1 with no opponent in the race: only the discount moves.
    DIGITS = {(0, 12): 1}
    OURS = _reach((0, 12))

    def test_a_far_digit_is_worth_more_the_longer_the_opponent_stalls(self):
        values = [best_chain(self.DIGITS, 1, self.OURS, their_delay=d).value for d in (0, 5, 10, 40)]

        self.assertEqual(values, sorted(values))
        self.assertGreater(values[-1], 2 * values[0])

    def test_it_never_exceeds_face_value(self):
        self.assertLess(best_chain(self.DIGITS, 1, self.OURS, their_delay=100000).value, 100.0)

    def test_a_racing_opponent_barely_moves_it(self):
        fresh = best_chain(self.DIGITS, 1, self.OURS).value
        brief = best_chain(self.DIGITS, 1, self.OURS, their_delay=2).value

        self.assertLess(brief / fresh, 1.3)


class HorizonTest(unittest.TestCase):
    """A bite we could only take after the game ends is worth nothing,
    and so is everything behind it."""

    def test_a_digit_beyond_the_horizon_is_worth_nothing(self):
        chain = best_chain({(0, 5): 1}, 1, _reach((0, 5)), horizon=4)

        self.assertEqual(chain.value, 0.0)
        self.assertEqual(chain.cells, ())

    def test_a_digit_inside_the_horizon_still_counts(self):
        self.assertGreater(best_chain({(0, 5): 1}, 1, _reach((0, 5)), horizon=5).value, 0.0)

    def test_the_run_stops_at_the_first_digit_out_of_time(self):
        digits = {(0, 2): 1, (0, 9): 2, (0, 3): 3}
        chain = best_chain(digits, 1, _reach((0, 2), (0, 9), (0, 3)), horizon=5)

        self.assertEqual(chain.cells, ((0, 2),))  # the 2 comes too late, so the 3 is never reached

    def test_no_horizon_means_no_limit(self):
        chain = best_chain({(0, 40): 1}, 1, {(0, 40): 40})

        self.assertGreater(chain.value, 0.0)


class ChainTest(unittest.TestCase):
    def test_the_target_is_the_bite_to_head_for(self):
        chain = Chain(cells=((1, 2), (3, 4)), value=10.0)

        self.assertEqual(chain.target, (1, 2))

    def test_an_empty_chain_points_at_its_fallback(self):
        chain = Chain(cells=(), value=0.0, fallback=(5, 6))

        self.assertEqual(chain.target, (5, 6))


if __name__ == "__main__":
    unittest.main()

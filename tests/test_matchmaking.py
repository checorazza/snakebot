import unittest
from unittest import mock

from bot.matchmaking import ChallengePolicy, name_forms, parse_names


class NameFormsTest(unittest.TestCase):
    def test_a_plain_name_is_lowercased_and_trimmed(self):
        self.assertEqual(name_forms("  Cobra "), frozenset({"cobra"}))

    def test_an_address_also_matches_by_its_local_part(self):
        self.assertEqual(name_forms("Ana@x.com"), frozenset({"ana@x.com", "ana"}))

    def test_a_blank_name_matches_nothing(self):
        self.assertEqual(name_forms("   "), frozenset())


class ParseNamesTest(unittest.TestCase):
    def test_empty_configuration_is_no_rule_at_all(self):
        self.assertEqual(parse_names(None), frozenset())
        self.assertEqual(parse_names(""), frozenset())

    def test_splits_on_commas_and_keeps_every_form(self):
        self.assertEqual(
            parse_names("Cobra, ana@x.com"),
            frozenset({"cobra", "ana@x.com", "ana"}),
        )

    def test_a_stray_comma_does_not_become_a_rule(self):
        # A blank entry that matched everything would silently turn an
        # allowlist into "accept nobody".
        self.assertEqual(parse_names("cobra,,"), frozenset({"cobra"}))


class AcceptsTest(unittest.TestCase):
    def test_no_lists_accepts_everyone(self):
        policy = ChallengePolicy()

        self.assertTrue(policy.accepts("anyone"))
        self.assertFalse(policy.filters_anything)

    def test_an_allowlist_accepts_only_those_named(self):
        policy = ChallengePolicy(allowed=parse_names("cobra,rivaltres"))

        self.assertTrue(policy.accepts("Cobra"))
        self.assertFalse(policy.accepts("someone-else"))
        self.assertTrue(policy.filters_anything)

    def test_a_blocklist_rejects_those_named_and_accepts_the_rest(self):
        policy = ChallengePolicy(blocked=parse_names("cobra"))

        self.assertFalse(policy.accepts("cobra"))
        self.assertTrue(policy.accepts("someone-else"))

    def test_blocking_beats_allowing(self):
        policy = ChallengePolicy(
            allowed=parse_names("cobra"), blocked=parse_names("cobra")
        )

        self.assertFalse(policy.accepts("cobra"))

    def test_matching_ignores_case(self):
        policy = ChallengePolicy(allowed=parse_names("Cobra"))

        self.assertTrue(policy.accepts("COBRA"))

    def test_a_rule_written_as_a_name_matches_an_address(self):
        policy = ChallengePolicy(allowed=parse_names("ana"))

        self.assertTrue(policy.accepts("ana@x.com"))

    def test_a_rule_written_as_an_address_matches_a_bare_name(self):
        policy = ChallengePolicy(allowed=parse_names("ana@x.com"))

        self.assertTrue(policy.accepts("ana"))


class DescribeTest(unittest.TestCase):
    def test_names_the_blocklist_when_that_is_the_reason(self):
        policy = ChallengePolicy(blocked=parse_names("cobra"))

        self.assertIn("BLOCKLIST", policy.describe("cobra"))

    def test_names_the_allowlist_otherwise(self):
        policy = ChallengePolicy(allowed=parse_names("someone"))

        self.assertIn("ALLOWLIST", policy.describe("cobra"))


class FromEnvTest(unittest.TestCase):
    """`load_dotenv` is stubbed out throughout: without that these tests
    would read whatever the developer happens to have in their own `.env`,
    and start failing the day someone configures a real filter."""

    def _policy_with(self, **env) -> ChallengePolicy:
        with mock.patch("bot.matchmaking.load_dotenv"):
            with mock.patch.dict("os.environ", env, clear=True):
                return ChallengePolicy.from_env()

    def test_reads_both_lists(self):
        policy = self._policy_with(
            CHALLENGE_ALLOWLIST="ana, beto", CHALLENGE_BLOCKLIST="cobra"
        )

        self.assertTrue(policy.accepts("ana"))
        self.assertFalse(policy.accepts("cobra"))
        self.assertFalse(policy.accepts("nadie"))

    def test_an_unconfigured_environment_accepts_everyone(self):
        policy = self._policy_with()

        self.assertTrue(policy.accepts("anyone"))
        self.assertFalse(policy.filters_anything)


if __name__ == "__main__":
    unittest.main()

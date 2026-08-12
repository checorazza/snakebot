import unittest
from unittest import mock

from config import BotConfig, DEFAULT_OUR_USERNAMES, DEFAULT_SERVER_URI


class BotConfigTest(unittest.TestCase):
    def test_argv_takes_precedence_over_env(self):
        with mock.patch.dict("os.environ", {"BOT_TOKEN": "env-token"}):
            config = BotConfig.load(["main.py", "argv-token"])
        self.assertEqual(config.token, "argv-token")

    def test_falls_back_to_env_var(self):
        with mock.patch.dict("os.environ", {"BOT_TOKEN": "env-token"}):
            config = BotConfig.load(["main.py"])
        self.assertEqual(config.token, "env-token")

    def test_raises_without_argv_or_env(self):
        # Patch out load_dotenv so a real .env file in the project (if any)
        # can't inject BOT_TOKEN and mask the case under test.
        with mock.patch("config.load_dotenv"), mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ValueError):
                BotConfig.load(["main.py"])

    def test_websocket_url_includes_token(self):
        config = BotConfig(token="abc", server_uri=DEFAULT_SERVER_URI)
        self.assertEqual(config.websocket_url, f"{DEFAULT_SERVER_URI}?token=abc")

    def test_our_usernames_defaults_to_the_builtin_list_without_env_var(self):
        config = BotConfig(token="abc")
        self.assertEqual(config.our_usernames, frozenset(DEFAULT_OUR_USERNAMES))

    def test_our_usernames_defaults_when_env_var_is_unset(self):
        with mock.patch("config.load_dotenv"), mock.patch.dict(
            "os.environ", {"BOT_TOKEN": "t"}, clear=True
        ):
            config = BotConfig.load(["main.py"])
        self.assertEqual(config.our_usernames, frozenset(DEFAULT_OUR_USERNAMES))

    def test_our_usernames_parses_a_comma_separated_env_var(self):
        with mock.patch("config.load_dotenv"), mock.patch.dict(
            "os.environ", {"BOT_TOKEN": "t", "OUR_USERNAMES": " alice , bob ,"}, clear=True
        ):
            config = BotConfig.load(["main.py"])
        self.assertEqual(config.our_usernames, frozenset({"alice", "bob"}))

    def test_our_usernames_falls_back_to_default_when_env_var_is_blank(self):
        with mock.patch("config.load_dotenv"), mock.patch.dict(
            "os.environ", {"BOT_TOKEN": "t", "OUR_USERNAMES": " , ,"}, clear=True
        ):
            config = BotConfig.load(["main.py"])
        self.assertEqual(config.our_usernames, frozenset(DEFAULT_OUR_USERNAMES))


if __name__ == "__main__":
    unittest.main()

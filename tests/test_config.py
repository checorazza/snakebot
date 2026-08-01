import unittest
from unittest import mock

from config import BotConfig, DEFAULT_SERVER_URI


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


if __name__ == "__main__":
    unittest.main()

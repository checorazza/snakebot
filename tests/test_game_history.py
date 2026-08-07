import json
import os
import tempfile
import unittest

from history.game_history import GameHistory


class GameHistoryTest(unittest.TestCase):
    def test_write_creates_log_file_with_entries(self):
        history = GameHistory()
        history.log_event("g_1", {"event": "your_turn"})
        history.log_action("g_1", {"action": "move"})

        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            os.chdir(tmp_dir)
            try:
                history.write("g_1")
                with open(os.path.join("logs", "game_g_1.log")) as f:
                    lines = f.read().splitlines()
            finally:
                os.chdir(cwd)

        self.assertEqual(lines[0], "< " + json.dumps({"event": "your_turn"}))
        self.assertEqual(lines[1], "> " + json.dumps({"action": "move"}))


if __name__ == "__main__":
    unittest.main()

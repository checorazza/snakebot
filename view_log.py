"""Replay a saved game visually.

`python view_log.py`                     -- pick a match from logs/ to replay
`python view_log.py logs/game_<id>.log`  -- replay that match directly

Use Prev/Next (or the Left/Right arrow keys) to step through a match.
"""
from __future__ import annotations

import sys
from pathlib import Path

from gui.log_picker import LogPicker
from gui.replay_window import ReplayWindow


def main() -> None:
    if len(sys.argv) >= 2:
        log_path = Path(sys.argv[1])
        if not log_path.is_file():
            print(f"no such file: {log_path}")
            return
        ReplayWindow(log_path).run()
        return

    LogPicker(on_select=lambda log_path: ReplayWindow(log_path).run()).run()


if __name__ == "__main__":
    main()

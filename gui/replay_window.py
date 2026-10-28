"""Tkinter window for stepping through a saved `game_<id>.log` file."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path

from game.state import board_from_event_data
from gui.board_canvas import BoardCanvas
from gui.replay_data import load_turns
from gui.status import format_status


class ReplayWindow:
    def __init__(self, log_path: Path):
        self._turns = load_turns(log_path)
        if not self._turns:
            raise ValueError(f"no your_turn/game_over events found in {log_path}")
        self._index = 0

        self._root = tk.Tk()
        self._root.title(f"Snake Challenge — replay: {log_path.name}")

        self._status_var = tk.StringVar()
        tk.Label(self._root, textvariable=self._status_var, anchor="w").pack(fill="x")

        self._canvas = BoardCanvas(self._root)

        controls = tk.Frame(self._root)
        controls.pack(fill="x")
        tk.Button(controls, text="<< Prev", command=self._prev).pack(side="left")
        tk.Button(controls, text="Next >>", command=self._next).pack(side="left")
        self._position_var = tk.StringVar()
        tk.Label(controls, textvariable=self._position_var).pack(side="right")

        self._root.bind("<Left>", lambda _event: self._prev())
        self._root.bind("<Right>", lambda _event: self._next())

        self._render()

    def _prev(self) -> None:
        self._index = max(0, self._index - 1)
        self._render()

    def _next(self) -> None:
        self._index = min(len(self._turns) - 1, self._index + 1)
        self._render()

    def _render(self) -> None:
        event, data = self._turns[self._index]
        board = board_from_event_data(data)
        self._canvas.draw(board, data.get("side", ""), data)
        self._status_var.set(format_status(event, data))
        self._position_var.set(f"turn {self._index + 1}/{len(self._turns)}")

    def run(self) -> None:
        self._root.mainloop()

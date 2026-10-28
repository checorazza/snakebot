"""Tkinter window that live-renders games as the bot plays them.

Runs its Tk mainloop on whichever thread calls `run()` (must be the main
thread). `push()` is thread-safe and can be called from the asyncio thread
running the bot -- it only enqueues; the actual redraw happens on the Tk
thread via `after()` polling, since Tkinter widgets aren't thread-safe.
"""
from __future__ import annotations

import queue
import tkinter as tk
from dataclasses import dataclass

from game.state import board_from_event_data
from gui.board_canvas import BoardCanvas
from gui.status import format_status

POLL_INTERVAL_MS = 50


@dataclass
class BoardUpdate:
    event: str
    data: dict


class LiveGameWindow:
    def __init__(self):
        self._queue: "queue.Queue[BoardUpdate]" = queue.Queue()

        self._root = tk.Tk()
        self._root.title("Snake Challenge — live")

        self._status_var = tk.StringVar(value="waiting for a game...")
        tk.Label(self._root, textvariable=self._status_var, anchor="w").pack(fill="x")

        self._canvas = BoardCanvas(self._root)

        self._root.after(POLL_INTERVAL_MS, self._poll)

    def push(self, update: BoardUpdate) -> None:
        self._queue.put(update)

    def _poll(self) -> None:
        try:
            while True:
                update = self._queue.get_nowait()
                board = board_from_event_data(update.data)
                self._canvas.draw(board, update.data.get("side", ""), update.data)
                self._status_var.set(format_status(update.event, update.data))
        except queue.Empty:
            pass
        self._root.after(POLL_INTERVAL_MS, self._poll)

    def run(self) -> None:
        self._root.mainloop()

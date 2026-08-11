"""Home screen shown on startup: choose to connect the bot live or replay
a saved match, instead of connecting immediately."""
from __future__ import annotations

import tkinter as tk
from typing import Callable


class HomeWindow:
    def __init__(
        self,
        status_text: str,
        can_connect: bool,
        on_connect: Callable[[], None],
        on_replay: Callable[[], None],
    ):
        self._on_connect = on_connect
        self._on_replay = on_replay

        self._root = tk.Tk()
        self._root.title("Snake Challenge")

        tk.Label(self._root, text="Snake Challenge", font=("Segoe UI", 16, "bold")).pack(
            padx=32, pady=(24, 4)
        )
        tk.Label(self._root, text=status_text, fg="gray30", wraplength=280, justify="center").pack(
            padx=32, pady=(0, 20)
        )

        connect_button = tk.Button(
            self._root, text="Connect bot", width=24, command=self._connect
        )
        connect_button.pack(padx=32, pady=4)
        if not can_connect:
            connect_button.config(state="disabled")

        tk.Button(
            self._root, text="Replay a saved match", width=24, command=self._replay
        ).pack(padx=32, pady=(4, 24))

    def _connect(self) -> None:
        self._root.destroy()
        self._on_connect()

    def _replay(self) -> None:
        self._root.destroy()
        self._on_replay()

    def run(self) -> None:
        self._root.mainloop()

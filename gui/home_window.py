"""Home screen shown on startup: choose to connect the bot live or replay
a saved match, instead of connecting immediately."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
from typing import Callable

from config import LaunchOptions
from history.game_history import LOGS_DIR, clear_logs

# Said under the close-out checkbox, because a bot that drives into its own
# body on purpose looks exactly like a bot with a bug. See `game.closeout`.
CLOSE_OUT_HINT = "The bot dies on purpose to lock the win in."


class HomeWindow:
    def __init__(
        self,
        status_text: str,
        can_connect: bool,
        on_connect: Callable[[LaunchOptions], None],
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

        defaults = LaunchOptions()

        self._gui_enabled_var = tk.BooleanVar(value=defaults.show_live_window)
        tk.Checkbutton(
            self._root, text="Show live game window", variable=self._gui_enabled_var
        ).pack(padx=32, pady=(0, 4))

        self._close_out_var = tk.BooleanVar(value=defaults.close_out)
        tk.Checkbutton(
            self._root,
            text="End the match on a 1500-point lead",
            variable=self._close_out_var,
        ).pack(padx=32, pady=0)
        tk.Label(self._root, text=CLOSE_OUT_HINT, fg="gray45", font=("Segoe UI", 8)).pack(
            padx=32, pady=(0, 12)
        )

        connect_button = tk.Button(
            self._root, text="Connect bot", width=24, command=self._connect
        )
        connect_button.pack(padx=32, pady=4)
        if not can_connect:
            connect_button.config(state="disabled")

        tk.Button(
            self._root, text="Replay a saved match", width=24, command=self._replay
        ).pack(padx=32, pady=4)

        tk.Button(
            self._root, text="Delete all logs", width=24, command=self._delete_logs
        ).pack(padx=32, pady=(4, 24))

    def _connect(self) -> None:
        chosen = LaunchOptions(
            show_live_window=self._gui_enabled_var.get(),
            close_out=self._close_out_var.get(),
        )
        self._root.destroy()
        self._on_connect(chosen)

    def _replay(self) -> None:
        self._root.destroy()
        self._on_replay()

    def _delete_logs(self) -> None:
        confirmed = messagebox.askyesno(
            "Delete all logs",
            f"Permanently delete every log file under {LOGS_DIR}/, including saved "
            "match replays and the training data collected from losses/ties?\n\n"
            "This cannot be undone.",
            icon="warning",
            parent=self._root,
        )
        if not confirmed:
            return

        removed = clear_logs()
        messagebox.showinfo(
            "Delete all logs",
            f"Deleted {removed} log file(s)." if removed else "No log files found.",
            parent=self._root,
        )

    def run(self) -> None:
        self._root.mainloop()

"""Tkinter window for picking which saved match to replay, from anywhere
under `logs/` -- both our wins (top-level) and everything filed under
`logs/training data/` (losses, ties, and unfinished games; see
`history.game_history`)."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from typing import Callable

from gui.replay_data import summarize

DEFAULT_LOGS_DIR = Path("logs")


class LogPicker:
    def __init__(self, on_select: Callable[[Path], None], logs_dir: Path = DEFAULT_LOGS_DIR):
        self._on_select = on_select
        # rglob, not glob -- recurses into logs/training data/ too, so
        # losses/ties end up in the picker alongside wins.
        self._logs = sorted(
            logs_dir.rglob("game_*.log"), key=lambda p: p.stat().st_mtime, reverse=True
        )

        self._root = tk.Tk()
        self._root.title("Snake Challenge — replay a saved match")

        if not self._logs:
            tk.Label(self._root, text=f"No logs found in {logs_dir}/", padx=20, pady=20).pack()
            return

        tk.Label(self._root, text="Double-click a match to replay it:", anchor="w").pack(
            fill="x", padx=8, pady=(8, 0)
        )

        self._listbox = tk.Listbox(
            self._root, width=70, height=min(len(self._logs), 20), font=("Courier New", 10)
        )
        for log_path in self._logs:
            self._listbox.insert("end", self._describe(log_path))
        self._listbox.selection_set(0)
        self._listbox.bind("<Double-Button-1>", lambda _event: self._select())
        self._listbox.pack(fill="both", expand=True, padx=8, pady=8)

        tk.Button(self._root, text="Replay selected", command=self._select).pack(pady=(0, 8))

    @staticmethod
    def _describe(log_path: Path) -> str:
        info = summarize(log_path)
        winner = info["winner"] or "unfinished"
        short_id = log_path.stem[-8:]  # trailing game-id fragment, whatever the filename scheme
        return (
            f"{short_id}  |  {info['player_1']} {info['score_1']}"
            f" vs {info['player_2']} {info['score_2']}"
            f"  |  winner: {winner}  |  {info['turns']} turns"
        )

    def _select(self) -> None:
        selection = self._listbox.curselection()
        if not selection:
            return
        log_path = self._logs[selection[0]]
        self._root.destroy()
        self._on_select(log_path)

    def run(self) -> None:
        self._root.mainloop()

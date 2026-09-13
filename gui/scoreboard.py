"""One line per game at the bottom of the terminal, rewritten in place.

Games overlap: the challenge site hands out several at once, so at one
log line per turn the terminal was three interleaved running scores
scrolling past at a few lines a second, and the only lines worth reading
-- the results -- were buried in them. This handler keeps the games in
progress as a block of live lines under the log, redraws the block on
every update, and lets everything else logged (`accepting challenge`,
`saved`, the final result) scroll away above it as usual.

It has to be the logging handler rather than something beside it: a log
line written while the block is on screen would land in the middle of
it. So the block is erased before each record and redrawn after, under
the handler's own lock, which also serialises the bot's asyncio thread
against whatever else logs. On a stream that isn't a terminal (output
redirected to a file) there is nothing to rewrite, so the block is not
drawn at all and the log reads as one result line per game.
"""
from __future__ import annotations

import logging
import shutil
import sys

CURSOR_UP = "\x1b[{}A"
CLEAR_TO_END_OF_SCREEN = "\x1b[J"

# Windows console API, for `_enable_ansi_on_windows`.
STD_OUTPUT_HANDLE = -11
STD_ERROR_HANDLE = -12
ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


class Scoreboard(logging.StreamHandler):
    def __init__(self, stream=None):
        super().__init__(stream)
        self._lines: dict[str, str] = {}
        self._drawn = 0
        self._live = _is_terminal(self.stream)
        if self._live:
            _enable_ansi_on_windows()

    def update(self, key: str, text: str) -> None:
        """Show `text` as `key`'s live line, replacing what it showed before."""
        self.acquire()
        try:
            self._erase()
            self._lines[key] = text
            self._draw()
        finally:
            self.release()

    def remove(self, key: str) -> None:
        """Take `key`'s line off the block -- the game is over, and its
        result gets logged like any other record."""
        self.acquire()
        try:
            self._erase()
            self._lines.pop(key, None)
            self._draw()
        finally:
            self.release()

    def emit(self, record: logging.LogRecord) -> None:
        self.acquire()
        try:
            self._erase()
            super().emit(record)
            self._draw()
        finally:
            self.release()

    def _erase(self) -> None:
        if self._drawn:
            self.stream.write(CURSOR_UP.format(self._drawn) + CLEAR_TO_END_OF_SCREEN)
            self._drawn = 0

    def _draw(self) -> None:
        if not self._live or not self._lines:
            return
        # A line that wraps takes two rows, and the cursor-up count in
        # `_erase` would then be one short -- so never let one wrap.
        width = shutil.get_terminal_size().columns - 1
        for text in self._lines.values():
            self.stream.write(self._render(text)[:width] + "\n")
        self.stream.flush()
        self._drawn = len(self._lines)

    def _render(self, text: str) -> str:
        """Dress a live line the way the formatter dresses a record, so it
        carries the time of its last update like every other line."""
        record = logging.LogRecord(__name__, logging.INFO, __file__, 0, text, None, None)
        return self.format(record)


def _is_terminal(stream) -> bool:
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def _enable_ansi_on_windows() -> None:  # pragma: no cover -- needs a Windows console
    """Legacy conhost ignores escape sequences until asked not to; Windows
    Terminal and mintty honour them regardless, so this is a no-op there."""
    if sys.platform != "win32":
        return
    import ctypes

    kernel32 = ctypes.windll.kernel32
    for std_handle in (STD_OUTPUT_HANDLE, STD_ERROR_HANDLE):
        handle = kernel32.GetStdHandle(std_handle)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)

"""Unbuffered terminal input for watch mode."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from types import FrameType, ModuleType
from typing import Any


def parse_key(data: bytes) -> str | None:
    """The one key in what a raw ``read`` returned.  An escape sequence (an arrow key is
    ``ESC [ A``) is a single key and not one the watch uses: ``None``.  Anything else is its first
    character; the rest of a burst (a paste, a key held down) is dropped, not queued."""
    if not data:
        return None
    if data[:1] == b"\x1b":
        return "\x1b" if len(data) == 1 else None
    text = data.decode("utf-8", "ignore")
    return text[:1] or None


class _Cbreak:
    """cbreak mode on a terminal fd, with the signals that would otherwise leave it set.

    SIGTERM raises ``SystemExit`` (so a ``finally`` runs); Ctrl-Z restores the mode, stops the
    process, and sets cbreak again when it is continued.  Everything it touches is injected, so
    the handlers are tested without a terminal.
    """

    def __init__(
        self,
        fd: int,
        termios: Any,
        tty: Any,
        signals: ModuleType,
        kill: Callable[[int, int], None],
    ) -> None:
        super().__init__()
        self._fd = fd
        self._termios = termios
        self._tty = tty
        self._signal = signals
        self._kill = kill
        self._saved: Any = None
        self._previous: dict[int, Any] = {}

    def enter(self) -> None:
        self._saved = self._termios.tcgetattr(self._fd)
        self._tty.setcbreak(self._fd)  # keys arrive unbuffered; Ctrl-C still interrupts
        for name, handler in (
            ("SIGTERM", self._on_term),
            ("SIGTSTP", self._on_tstp),
            ("SIGCONT", self._on_cont),
        ):
            number = getattr(self._signal, name, None)
            if number is not None:
                self._previous[number] = self._signal.signal(number, handler)

    def leave(self) -> None:
        for number, previous in self._previous.items():
            _ = self._signal.signal(number, previous)
        self._previous.clear()
        self._restore()

    def _restore(self) -> None:
        self._termios.tcsetattr(self._fd, self._termios.TCSADRAIN, self._saved)

    def _on_term(self, number: int, frame: FrameType | None) -> None:
        raise SystemExit(128 + number)

    def _on_tstp(self, number: int, frame: FrameType | None) -> None:
        self._restore()
        _ = self._signal.signal(number, self._signal.SIG_DFL)
        self._kill(os.getpid(), number)  # stops here until SIGCONT

    def _on_cont(self, number: int, frame: FrameType | None) -> None:
        self._tty.setcbreak(self._fd)
        tstp = getattr(self._signal, "SIGTSTP", None)
        if tstp is not None:
            _ = self._signal.signal(tstp, self._on_tstp)


class TerminalKeys:
    """Keys from a real console: ``msvcrt`` on Windows, the raw fd elsewhere.

    On POSIX the fd is read with ``os.read``, never through ``sys.stdin``: a buffered text
    stream swallows everything waiting on the fd into a userspace buffer that ``select`` and
    ``tcflush`` cannot see, so keys would lag and stale ones would fire later.
    """

    def __init__(self) -> None:
        super().__init__()
        self._select: Callable[..., Any] | None = None
        self._read: Callable[[int, int], bytes] = os.read

    @contextmanager
    def raw(self) -> Generator[None, None, None]:
        if sys.platform == "win32":
            yield  # `msvcrt` reads keys without any mode switch
            return
        import signal
        import termios
        import tty

        mode = _Cbreak(sys.stdin.fileno(), termios, tty, signal, os.kill)
        mode.enter()
        try:
            yield
        finally:
            mode.leave()

    def read(self) -> str | None:
        if sys.platform == "win32":
            import msvcrt

            if not msvcrt.kbhit():
                return None
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):  # an arrow or function key: its code follows
                _ = msvcrt.getwch()
                return None
            return key
        if self._select is None:
            import select

            self._select = select.select
        fd = sys.stdin.fileno()
        ready, _, _ = self._select([fd], [], [], 0)
        return parse_key(self._read(fd, 64)) if ready else None

    def flush(self) -> None:
        if sys.platform == "win32":
            import msvcrt

            while msvcrt.kbhit():
                _ = msvcrt.getwch()
            return
        import termios

        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)

    def prompt(self, text: str) -> str | None:
        try:
            return input(text)
        except (EOFError, KeyboardInterrupt):  # Ctrl-D, or Ctrl-C: cancel the prompt
            _ = sys.stdout.write("\n")
            return None

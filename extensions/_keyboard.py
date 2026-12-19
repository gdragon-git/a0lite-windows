"""
extensions/_keyboard.py — Windows keyboard via msvcrt polling.

Replaces the stock termios/tty keyboard() from extensions.input for Windows.
Polls msvcrt.kbhit() via asyncio.call_later, maps extended keys to VT byte
sequences, feeds bytes to extensions.input.on_input, and detects terminal
resize via os.get_terminal_size to trigger extensions.input.resizing().
"""

import asyncio
import os
import sys
import msvcrt
from typing import Callable, Optional

_POLL_INTERVAL = 0.02  # 20ms polling interval
_RESIZE_CHECK_INTERVAL = 0.2  # 200ms (every 10 ticks)

# VT byte sequences for extended keys, matching extensions.input.KEYS
_VT_KEYS = {
    # Arrow keys: msvcrt special codes 0 or 0xe0 + second byte
    (0, 72): b"\x1b[A",   # Up
    (0, 80): b"\x1b[B",   # Down
    (0, 77): b"\x1b[C",   # Right
    (0, 75): b"\x1b[D",   # Left
    (0, 71): b"\x1b[H",   # Home
    (0, 79): b"\x1b[F",   # End
    (0, 83): b"\x1b[3~",  # Delete
    (0, 82): b"\x1b[2~",  # Insert
    (0, 73): b"\x1b[5~",  # Page Up
    (0, 81): b"\x1b[6~",  # Page Down
    (0, 59): b"\x1b[11~",  # F1 (not in KEYS but harmless)
    # Extended (0xe0 prefix) keys
    (0xe0, 83): b"\x1b[3~",  # Delete
    (0xe0, 82): b"\x1b[2~",  # Insert
    (0xe0, 81): b"\x1b[6~",  # Page Down
    (0xe0, 71): b"\x1b[H",   # Home
    (0xe0, 79): b"\x1b[F",   # End
    (0xe0, 75): b"\x1b[D",   # Left
    (0xe0, 77): b"\x1b[C",   # Right
    (0xe0, 72): b"\x1b[A",   # Up
    (0xe0, 80): b"\x1b[B",   # Down
    (0xe0, 73): b"\x1b[5~",  # Page Up
}

# Ctrl+key combinations: msvcrt special codes 0 + control char
_CTRL_KEYS = {
    0: b"\x00",   # Ctrl+Space / NUL
    1: b"\x01",   # Ctrl+A
    2: b"\x02",   # Ctrl+B
    3: b"\x03",   # Ctrl+C
    4: b"\x04",   # Ctrl+D
    5: b"\x05",   # Ctrl+E
    6: b"\x06",   # Ctrl+F
    7: b"\x07",   # Ctrl+G
    8: b"\x08",   # Ctrl+H / Backspace
    9: b"\x09",   # Ctrl+I / Tab
    10: b"\x0a",  # Ctrl+J / Line Feed
    11: b"\x0b",  # Ctrl+K
    12: b"\x0c",  # Ctrl+L
    13: b"\x0d",  # Ctrl+M / Enter
    14: b"\x0e",  # Ctrl+N
    15: b"\x0f",  # Ctrl+O
    16: b"\x10",  # Ctrl+P
    17: b"\x11",  # Ctrl+Q
    18: b"\x12",  # Ctrl+R
    19: b"\x13",  # Ctrl+S
    20: b"\x14",  # Ctrl+T
    21: b"\x15",  # Ctrl+U
    22: b"\x16",  # Ctrl+V
    23: b"\x17",  # Ctrl+W
    24: b"\x18",  # Ctrl+X
    25: b"\x19",  # Ctrl+Y
    26: b"\x1a",  # Ctrl+Z
    27: b"\x1b",  # Escape
    28: b"\x1c",  # Ctrl+\
    29: b"\x1d",  # Ctrl+]
    30: b"\x1e",  # Ctrl+^
    31: b"\x1f",  # Ctrl+_
}


def keyboard() -> Callable[[], None]:
    """Set up Windows keyboard polling. Returns a synchronous release function.

    Polls msvcrt.kbhit() via asyncio.call_later, maps keys to VT byte
    sequences, feeds them to extensions.input.on_input, and checks for
    terminal resize to call extensions.input.resizing().
    """
    from extensions import input as _input

    loop = asyncio.get_running_loop()
    _state = _KeyboardState(loop, _input)
    _state.start()
    return _state.release


class _KeyboardState:
    """Manages the polling loop and holds cancellable state for release."""

    def __init__(self, loop: asyncio.AbstractEventLoop, input_module) -> None:
        self._loop = loop
        self._input = input_module
        self._handle: Optional[asyncio.TimerHandle] = None
        self._released = False
        try:
            self._last_size = os.get_terminal_size()
        except OSError:
            self._last_size = None
        self._tick_count = 0

    def start(self) -> None:
        """Begin the polling loop."""
        self._poll()

    def _poll(self) -> None:
        """Schedule the next poll."""
        if self._released:
            return
        self._handle = self._loop.call_later(_POLL_INTERVAL, self._tick)

    def _tick(self) -> None:
        """One poll tick: read available keys and check for resize."""
        if self._released:
            return

        # --- Key input ---
        data = self._read_keys()
        if data:
            self._input.on_input(data)

        # --- Resize detection (every 10 ticks) ---
        self._tick_count += 1
        if self._tick_count >= round(_RESIZE_CHECK_INTERVAL / _POLL_INTERVAL):
            self._tick_count = 0
            try:
                size = os.get_terminal_size()
                if size != self._last_size:
                    self._last_size = size
                    self._input.resizing()
            except OSError:
                pass

        # Schedule next poll
        self._poll()

    def _read_keys(self) -> bytes:
        """Read all available key presses from msvcrt, returning UTF-8 bytes."""
        result = bytearray()
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            code = ord(ch)

            if code == 0 or code == 0xe0:
                # The second code is buffered by the CRT, not necessarily visible to kbhit.
                second = ord(msvcrt.getwch())
                data = _VT_KEYS.get((code, second))
                if data is None and code == 0:
                    data = _CTRL_KEYS.get(second)
                if data:
                    result.extend(data)
            else:
                # Regular character
                result.extend(ch.encode("utf-8"))

        return bytes(result)

    def release(self) -> None:
        """Cancel the polling loop. Synchronous."""
        self._released = True
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None

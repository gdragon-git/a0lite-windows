"""
test_input.py — Tests for extensions/_keyboard.py and the core.ui.read redirect hook.

Run with:
    python -I -B -X utf8 test_input.py
"""

import asyncio
import contextlib
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import a0lite

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(a0lite.__path__))))


# ---------------------------------------------------------------------------
# Bootstrap: create temp A0LITE_HOME, copy plugin files, chdir, load extensions
# ---------------------------------------------------------------------------

_TMPDIR = None
_CWD = None


def bootstrap():
    """Set up isolated A0LITE_HOME and load extensions (same pattern as check_integration)."""
    global _TMPDIR, _CWD
    _TMPDIR = tempfile.mkdtemp()
    target = Path(_TMPDIR) / "config" / ".a0lite" / "plugins" / "gdragon" / "windows"
    target.mkdir(parents=True)
    shutil.copy(KIT / "plugin.json", target)
    shutil.copytree(
        KIT / "extensions",
        target / "extensions",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    os.environ["A0LITE_HOME"] = _TMPDIR
    _CWD = os.getcwd()
    os.chdir(_TMPDIR)

    from core import extensions
    extensions.load([])


def cleanup():
    os.chdir(_CWD)
    shutil.rmtree(_TMPDIR, ignore_errors=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run_async(coro):
    """Run an async coroutine to completion."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Test: _keyboard module loads and keyboard() exists
# ---------------------------------------------------------------------------

def test_keyboard_import():
    """_keyboard module is importable and exposes keyboard()."""
    from plugins.gdragon.windows.extensions._keyboard import keyboard
    assert callable(keyboard), "keyboard() should be callable"
    print("PASS: test_keyboard_import")


# ---------------------------------------------------------------------------
# Test: keyboard() returns a release callable (mocked msvcrt + event loop)
# ---------------------------------------------------------------------------

async def test_keyboard_release():
    """keyboard() returns a sync release function that cancels polling."""
    from plugins.gdragon.windows.extensions._keyboard import keyboard

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.return_value = False

        release = keyboard()
        assert callable(release), "Release should be callable"
        release()

    print("PASS: test_keyboard_release")


# ---------------------------------------------------------------------------
# Test: msvcrt key mapping — regular characters
# ---------------------------------------------------------------------------

async def test_key_mapping_regular():
    """Regular characters are encoded as UTF-8 and passed to on_input."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.return_value = "a"

        data = state._read_keys()
        assert data == b"a", f"Expected b'a', got {data!r}"

    print("PASS: test_key_mapping_regular")


# ---------------------------------------------------------------------------
# Test: msvcrt key mapping — arrow keys (VT bytes)
# ---------------------------------------------------------------------------

async def test_key_mapping_arrows():
    """Arrow keys produce correct VT byte sequences."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    # Up arrow: 0x00, 0x48 -> b"\x1b[A"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\x00", "H"]
        data = state._read_keys()
        assert data == b"\x1b[A", f"Up arrow: expected b'\\x1b[A', got {data!r}"

    # Down arrow: 0x00, 0x50 -> b"\x1b[B"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\x00", "P"]
        data = state._read_keys()
        assert data == b"\x1b[B", f"Down arrow: expected b'\\x1b[B', got {data!r}"

    # Right arrow: 0x00, 0x4d -> b"\x1b[C"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\x00", "M"]
        data = state._read_keys()
        assert data == b"\x1b[C", f"Right arrow: expected b'\\x1b[C', got {data!r}"

    # Left arrow: 0x00, 0x4b -> b"\x1b[D"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\x00", "K"]
        data = state._read_keys()
        assert data == b"\x1b[D", f"Left arrow: expected b'\\x1b[D', got {data!r}"

    print("PASS: test_key_mapping_arrows")


# ---------------------------------------------------------------------------
# Test: msvcrt key mapping — extended (0xe0) keys
# ---------------------------------------------------------------------------

async def test_key_mapping_extended():
    """Extended keys (0xe0 prefix) produce correct VT byte sequences."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    # Home (0xe0, 0x47) -> b"\x1b[H"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\xe0", "G"]
        data = state._read_keys()
        assert data == b"\x1b[H", f"Home: expected b'\\x1b[H', got {data!r}"

    # End (0xe0, 0x4f) -> b"\x1b[F"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\xe0", "O"]
        data = state._read_keys()
        assert data == b"\x1b[F", f"End: expected b'\\x1b[F', got {data!r}"

    # Delete (0xe0, 0x53) -> b"\x1b[3~"
    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\xe0", "S"]
        data = state._read_keys()
        assert data == b"\x1b[3~", f"Delete: expected b'\\x1b[3~', got {data!r}"

    print("PASS: test_key_mapping_extended")


# ---------------------------------------------------------------------------
# Test: Ctrl+key mapping
# ---------------------------------------------------------------------------

async def test_key_mapping_ctrl():
    """Ctrl+C (code 3) produces b'\\x03'."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.side_effect = ["\x00", "\x03"]
        data = state._read_keys()
        assert data == b"\x03", f"Ctrl+C: expected b'\\x03', got {data!r}"

    print("PASS: test_key_mapping_ctrl")


# ---------------------------------------------------------------------------
# Test: UTF-8 multi-byte characters
# ---------------------------------------------------------------------------

async def test_key_mapping_utf8():
    """Non-ASCII characters are encoded as UTF-8."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.return_value = "\u00e9"  # e-acute
        data = state._read_keys()
        expected = "\u00e9".encode("utf-8")
        assert data == expected, f"Expected {expected!r}, got {data!r}"

    print("PASS: test_key_mapping_utf8")


# ---------------------------------------------------------------------------
# Test: resize detection calls resizing()
# ---------------------------------------------------------------------------

async def test_resize_detection():
    """Terminal size change triggers resizing()."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()

    original_size = os.terminal_size((80, 24))
    state = _KeyboardState(loop, mock_input)
    state._last_size = original_size

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.return_value = False

        # Same size: no resize call
        with patch("plugins.gdragon.windows.extensions._keyboard.os.get_terminal_size", return_value=original_size):
            state._tick()
            # The initial _tick in start() may have called resizing; reset
            mock_input.resizing.reset_mock()

        # New size: triggers resizing
        new_size = os.terminal_size((100, 24))
        with patch("plugins.gdragon.windows.extensions._keyboard.os.get_terminal_size", return_value=new_size):
            for _ in range(8):
                state._tick()
                mock_input.resizing.assert_not_called()
            state._tick()
            mock_input.resizing.assert_called_once()

    state.release()
    print("PASS: test_resize_detection")


# ---------------------------------------------------------------------------
# Test: _tick feeds bytes to on_input
# ---------------------------------------------------------------------------

async def test_tick_feeds_on_input():
    """_tick reads available keys and passes them to on_input."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.side_effect = [True, False]
        mock_msvcrt.getwch.return_value = "x"

        state._tick()
        mock_input.on_input.assert_called_with(b"x")

    state.release()
    print("PASS: test_tick_feeds_on_input")


# ---------------------------------------------------------------------------
# Test: release cancels polling
# ---------------------------------------------------------------------------

async def test_release_cancels():
    """After release, no more polling happens."""
    from plugins.gdragon.windows.extensions._keyboard import _KeyboardState

    loop = asyncio.get_running_loop()
    mock_input = MagicMock()
    state = _KeyboardState(loop, mock_input)

    # Let one tick happen
    await asyncio.sleep(0.03)

    # Release
    state.release()
    assert state._released, "State should be marked released"

    # on_input should not be called after release
    mock_input.on_input.reset_mock()
    await asyncio.sleep(0.05)
    mock_input.on_input.assert_not_called()

    print("PASS: test_release_cancels")


# ---------------------------------------------------------------------------
# Test: core.ui.read hook with redirected stdin (subprocess)
# ---------------------------------------------------------------------------

async def test_ui_read_redirect():
    """core.ui.read with redirected stdin returns lines and None at EOF."""
    import subprocess

    script = r"""
import asyncio, sys
sys.path.insert(0, {a0lite_path!r})
{home_setup}

from core import extensions
extensions.load([])

from core import ui

async def main():
    lines = []
    while True:
        line = await ui.read()
        if line is None:
            break
        lines.append(line)
    print(repr(lines))

asyncio.run(main())
""".format(
        a0lite_path=str(next(iter(a0lite.__path__))),
        home_setup=f'import os; os.environ["A0LITE_HOME"]={_TMPDIR!r}',
    )

    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", script],
        input=b"hello\nworld\n",
        capture_output=True,
        timeout=10,
        cwd=_TMPDIR,
    )
    stdout = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr = proc.stderr.decode("utf-8", errors="replace").strip()
    assert proc.returncode == 0, f"Process failed: stderr={stderr!r}"
    assert stdout == "['hello', 'world']", f"Expected ['hello', 'world'], got {stdout!r}"
    print("PASS: test_ui_read_redirect")


# ---------------------------------------------------------------------------
# Test: core.ui.read hook — EOF produces None
# ---------------------------------------------------------------------------

async def test_ui_read_eof():
    """core.ui.read returns None on empty stdin (immediate EOF)."""
    import subprocess

    script = r"""
import asyncio, sys
sys.path.insert(0, {a0lite_path!r})
{home_setup}

from core import extensions
extensions.load([])

from core import ui

async def main():
    line = await ui.read()
    print(repr(line))

asyncio.run(main())
""".format(
        a0lite_path=str(next(iter(a0lite.__path__))),
        home_setup=f'import os; os.environ["A0LITE_HOME"]={_TMPDIR!r}',
    )

    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", script],
        input=b"",
        capture_output=True,
        timeout=10,
        cwd=_TMPDIR,
    )
    stdout = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr = proc.stderr.decode("utf-8", errors="replace").strip()
    assert proc.returncode == 0, f"Process failed: stderr={stderr!r}"
    assert stdout == "None", f"Expected None, got {stdout!r}"
    print("PASS: test_ui_read_eof")


# ---------------------------------------------------------------------------
# Test: real A0lite hooks — keyboard() is callable via extensions.input.keyboard
# ---------------------------------------------------------------------------

async def test_hooks_loaded():
    """After extensions.load, the hooks are registered."""
    from core import extensions
    extensions.load([])

    from core.extensions import _before

    target = "extensions.input.keyboard"
    assert target in _before, f"Hook {target} not registered"

    target = "core.ui.read"
    assert target in _before, f"Hook {target} not registered"

    print("PASS: test_hooks_loaded")


# ---------------------------------------------------------------------------
# Test: integration — keyboard() through the hook system
# ---------------------------------------------------------------------------

async def test_keyboard_through_hook():
    """extensions.input.keyboard() returns a callable via the hook system."""
    from core import extensions
    extensions.load([])

    from extensions import input as _input

    with patch("plugins.gdragon.windows.extensions._keyboard.msvcrt") as mock_msvcrt:
        mock_msvcrt.kbhit.return_value = False

        release = _input.keyboard()
        assert callable(release), "keyboard() should return a callable"
        release()

    print("PASS: test_keyboard_through_hook")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    tests = [
        test_keyboard_import,
        test_keyboard_release,
        test_key_mapping_regular,
        test_key_mapping_arrows,
        test_key_mapping_extended,
        test_key_mapping_ctrl,
        test_key_mapping_utf8,
        test_resize_detection,
        test_tick_feeds_on_input,
        test_release_cancels,
        test_ui_read_redirect,
        test_ui_read_eof,
        test_hooks_loaded,
        test_keyboard_through_hook,
    ]
    bootstrap()
    passed = 0
    failed = 0
    for test in tests:
        try:
            if asyncio.iscoroutinefunction(test):
                run_async(test())
            else:
                test()
            passed += 1
        except Exception as e:
            failed += 1
            import traceback
            print(f"FAIL: {test.__name__}")
            traceback.print_exc()
    cleanup()
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

"""
test_jobs.py — Jobs tests exercising actual extensions.terminal via a loaded plugin on native Windows.

Run with:
    python -I -B -X utf8 test_jobs.py
"""

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Insert current directory so we can import sibling modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Make a0lite importable and set up isolated A0LITE_HOME with our plugin
import a0lite as _a0lite
sys.path.insert(0, str(next(iter(_a0lite.__path__))))

_TMP = tempfile.mkdtemp(prefix="a0win-jobs-")
os.environ["A0LITE_HOME"] = _TMP
_target = Path(_TMP) / "config" / ".a0lite" / "plugins" / "gdragon" / "windows"
_target.mkdir(parents=True)
_kit = Path(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(_kit / "plugin.json", _target)
shutil.copytree(_kit / "extensions", _target / "extensions",
                ignore=shutil.ignore_patterns("__pycache__"))

from core import extensions as _ext
_ext.load([])
from extensions import terminal


def run_async(coro):
    """Run an async coroutine to completion."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def test_background_start_sleep_then_output():
    """Start-Sleep in background, then output appears; shell stays alive."""
    terminal.shells.clear()
    result = await terminal.terminal(command="Start-Sleep -Seconds 2", background=True)
    assert result.ok is None, f"Expected ok=None for background, got {result.ok!r}"
    assert "background" in result.text.lower(), f"Expected background message, got {result.text!r}"

    shell = terminal.shells.get(0)
    assert shell is not None, "Shell should exist in terminal.shells"
    assert shell.busy, "Shell should be busy while sleeping"

    # Wait for the sleep to finish
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Shell did not become idle within 6 seconds"
    assert not shell.busy, "Shell should not be busy after completion"
    assert shell.exited() is None, "Shell process should still be alive"

    shell.close()
    terminal.shells.clear()
    print("PASS: test_background_start_sleep_then_output")


async def test_completion():
    """Command that completes with output; verify text and status."""
    terminal.shells.clear()
    result = await terminal.terminal(command="Write-Output 'hello_jobs'")
    assert isinstance(result, str) or hasattr(result, "text"), "Result should be str or Result"
    text = result if isinstance(result, str) else result.text
    ok = True if isinstance(result, str) else result.ok
    assert ok, f"Expected ok=True, got {ok!r}"
    assert "hello_jobs" in text, f"Expected 'hello_jobs' in output, got {text!r}"

    shell = terminal.shells.get(0)
    assert shell is not None
    assert shell.status == "0", f"Expected status '0', got {shell.status!r}"

    shell.close()
    terminal.shells.clear()
    print("PASS: test_completion")


async def test_cancellation_with_send_chr3():
    """Cancel a running command with send(chr(3)); shell terminates (exit code 1)."""
    terminal.shells.clear()
    # Start a long sleep in background so we have time to cancel
    await terminal.terminal(command="Start-Sleep -Seconds 30", background=True)
    shell = terminal.shells.get(0)
    assert shell is not None
    assert shell.busy, "Shell should be busy during sleep"

    # Cancel: send chr(3)
    shell.send(chr(3))
    shell.absorb()

    # wait_idle should resolve (process exits after chr(3) closes stdin)
    idle = await shell.wait_idle(timeout=3.0)
    assert idle, "Shell did not become idle after cancellation"

    # After chr(3) on Windows, the pwsh process terminates
    assert shell.exited() is not None, "Process should have exited after chr(3)"
    assert isinstance(shell.exited(), int), f"Expected int exit code, got {type(shell.exited())}"

    shell.close()
    terminal.shells.clear()
    print("PASS: test_cancellation_with_send_chr3")


async def test_reset_and_subsequent_success():
    """Reset a shell and run a successful command on a new shell."""
    terminal.shells.clear()
    # First command: a long sleep (we'll cancel via reset)
    await terminal.terminal(command="Start-Sleep -Seconds 60", background=True)
    shell = terminal.shells.get(0)
    assert shell is not None

    # Reset: close old shell, create new one, run 6*7
    result = await terminal.terminal(command="6*7", reset=True)
    text = result if isinstance(result, str) else result.text
    ok = True if isinstance(result, str) else result.ok
    assert ok, f"Expected ok=True after reset, got {ok!r}"
    assert "42" in text, f"Expected '42' in output, got {text!r}"

    shell = terminal.shells.get(0)
    assert shell is not None
    assert shell.status == "0", f"Expected status '0', got {shell.status!r}"

    shell.close()
    terminal.shells.clear()
    print("PASS: test_reset_and_subsequent_success")


async def test_no_leaked_pwsh():
    """After all tests, no pwsh processes should remain from our shells."""
    # All shells were closed in prior tests; verify by creating and closing
    terminal.shells.clear()
    shell = terminal.create_shell()
    shell.run("1+1")
    await shell.wait_idle(timeout=6.0)
    shell.close()
    assert shell.exited() is not None, "Process should exit after close()"
    terminal.shells.clear()
    print("PASS: test_no_leaked_pwsh")


def main():
    tests = [
        test_background_start_sleep_then_output,
        test_completion,
        test_cancellation_with_send_chr3,
        test_reset_and_subsequent_success,
        test_no_leaked_pwsh,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            run_async(test())
            passed += 1
        except Exception as e:
            failed += 1
            print(f"FAIL: {test.__name__} — {e}")
            # Clean up any leftover shells
            try:
                for s in terminal.shells.values():
                    s.close()
                terminal.shells.clear()
            except Exception:
                pass
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

"""
test_shell.py — Tests for extensions/_shell.py on native Windows.

Run with:
    python -I -B test_shell.py
"""

import asyncio
import sys
import os

# Insert current directory so we can import sibling extensions/_shell.py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from extensions._shell import create_shell, Shell


def run_async(coro):
    """Run an async coroutine to completion."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def test_arithmetic():
    """Assert 42 from 6*7."""
    shell = create_shell()
    shell.run("6*7")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Shell did not become idle within 6 seconds"
    assert "42" in shell.text, f"Expected 42 in output, got: {shell.text!r}"
    assert shell.status == "0", f"Expected status 0, got {shell.status!r}"
    shell.close()
    print("PASS: test_arithmetic — 42 from 6*7")


async def test_persistence():
    """Variable set in one command is visible in the next."""
    shell = create_shell()
    shell.run("$global:x = 99")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "First command timed out"

    shell.run("$global:x")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Second command timed out"
    assert "99" in shell.text, f"Expected 99 in output, got: {shell.text!r}"
    shell.close()
    print("PASS: test_persistence — variable persists between commands")


async def test_nonzero_status():
    """Throw produces nonzero status."""
    shell = create_shell()
    shell.run("throw 'oops'")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Throw command timed out"
    assert shell.status != "0", f"Expected nonzero status, got {shell.status!r}"
    shell.close()
    print("PASS: test_nonzero_status — throw yields nonzero status")


async def test_exit_code_native():
    """Native command exit 7 is preserved as status '7', then 6*7 succeeds."""
    shell = create_shell()
    shell.run("cmd.exe /d /c exit 7")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Exit-code command timed out"
    assert shell.status == "7", f"Expected status '7', got {shell.status!r}"

    shell.run("6*7")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle, "Follow-up 6*7 timed out"
    assert "42" in shell.text, f"Expected 42 in output, got: {shell.text!r}"
    assert shell.status == "0", f"Expected status 0 after reset, got {shell.status!r}"
    shell.close()
    print("PASS: test_exit_code_native — exit 7 preserved, then success resets")


async def test_cleanup():
    """close() terminates the process without hanging."""
    shell = create_shell()
    shell.run("Start-Sleep -Seconds 30")
    # Don't wait for idle; just close while busy
    shell.close()
    assert shell.exited() is not None, "Process should have exited after close()"
    assert isinstance(shell.exited(), int), f"Expected int exit code, got {type(shell.exited())}"
    print("PASS: test_cleanup — close() terminates process")


async def test_live_none():
    """exited() returns None while the shell process is still alive."""
    shell = create_shell()
    assert shell.exited() is None, f"Expected None while alive, got {shell.exited()!r}"
    shell.run("1+1")
    idle = await shell.wait_idle(timeout=6.0)
    assert idle
    assert shell.exited() is None, "Should still be None after a command"
    shell.close()
    print("PASS: test_live_none — exited() returns None while alive")


async def test_timeout():
    """wait_idle returns False after 6 seconds on a long command."""
    shell = create_shell()
    shell.run("Start-Sleep -Seconds 10")
    # Use a shorter timeout to prove the mechanism works
    result = await shell.wait_idle(timeout=1.0)
    assert result is False, "Expected timeout (False) for long command"
    shell.close()
    print("PASS: test_timeout — poll loop times out correctly")


def main():
    tests = [
        test_arithmetic,
        test_persistence,
        test_nonzero_status,
        test_exit_code_native,
        test_cleanup,
        test_live_none,
        test_timeout,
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
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

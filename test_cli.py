"""
test_cli.py — CLI integration tests with the plugin installed in a temp A0LITE_HOME.

Runs real `sys.executable -m a0lite` commands (plugins list, wincheck, sessions,
restart twice) via subprocess with cwd=temp, then tests cwd across available drives
via a persistent PowerShell shell.

Run with:
    python -I -B -X utf8 test_cli.py
"""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import a0lite

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(a0lite.__path__))))
sys.path.insert(0, str(KIT))

from extensions._shell import create_shell


def run_async(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Bootstrap: temp dir with spaces, plugin installed, config written
# ---------------------------------------------------------------------------

def bootstrap():
    """Create temp A0LITE_HOME with spaces in path, install plugin, write config."""
    tmp = tempfile.mkdtemp(prefix="a0win cli ")  # spaces in path
    target = Path(tmp) / "config" / ".a0lite" / "plugins" / "gdragon" / "windows"
    target.mkdir(parents=True)
    shutil.copy(KIT / "plugin.json", target)
    shutil.copytree(
        KIT / "extensions",
        target / "extensions",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    os.environ["A0LITE_HOME"] = tmp

    # Write config.json with update off so the plugin manager doesn't try to
    # download from a remote source.
    config_dir = Path(tmp) / "config" / ".a0lite"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_file = config_dir / "config.json"
    config_file.write_text('{"update":"off"}\n', encoding="utf-8")

    return tmp


def cli(args, cwd, timeout=10):
    """Run `sys.executable -m a0lite <args>` from cwd, capture output."""
    result = subprocess.run(
        [sys.executable, "-m", "a0lite", *args],
        capture_output=True,
        cwd=cwd,
        timeout=timeout,
        env={**os.environ, "A0LITE_HOME": cwd},
    )
    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")
    return result.returncode, stdout, stderr


# ---------------------------------------------------------------------------
# CLI tests
# ---------------------------------------------------------------------------

def test_plugins_list(tmp):
    """`plugins list` shows gdragon/windows as on."""
    rc, out, err = cli(["plugins", "list"], tmp)
    assert rc == 0, f"plugins list failed (rc={rc}): {err}"
    assert "gdragon/windows" in out, f"Expected gdragon/windows in output, got: {out!r}"
    assert "on" in out.lower(), f"Expected 'on' state in output, got: {out!r}"
    print("PASS: test_plugins_list")


def test_wincheck(tmp):
    """`wincheck` prints os.name=nt and confirms plugin loaded."""
    rc, out, err = cli(["wincheck"], tmp)
    assert rc == 0, f"wincheck failed (rc={rc}): {err}"
    assert "os.name=nt" in out, f"Expected 'os.name=nt', got: {out!r}"
    assert "Windows plugin loaded" in out, f"Expected plugin message, got: {out!r}"
    print("PASS: test_wincheck")


def test_sessions(tmp):
    """`sessions` runs without error."""
    rc, out, err = cli(["sessions"], tmp)
    assert rc == 0, f"sessions failed (rc={rc}): {err}"
    print("PASS: test_sessions")


def test_restart(tmp):
    """Two restarts: each replaces the process via execve, exits cleanly."""
    for i in range(2):
        rc, out, err = cli(["restart","wincheck"], tmp, timeout=10)
        assert rc == 0 and "os.name=nt" in out, f"restart #{i + 1} failed (rc={rc}): {err}"
    print("PASS: test_restart (x2)")


# ---------------------------------------------------------------------------
# Shell test: persistent PowerShell, cwd across available drives
# ---------------------------------------------------------------------------

async def test_drive_cwd():
    """Use a second local fixed drive when present, otherwise two temp directories."""
    import ctypes
    with tempfile.TemporaryDirectory() as tmp:
        first = Path(tmp).resolve()
        second = first / "space in path"
        second.mkdir()
        drives = [Path(f"{letter}:/") for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ"
                  if ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") == 3]
        other = next((path for path in drives if path.drive != first.drive and path.is_dir()), second)
        shell = create_shell()
        try:
            for target in (first, other, second):
                quoted = str(target).replace("'", "''")
                shell.run(f"Set-Location -LiteralPath '{quoted}'")
                assert await shell.wait_idle(timeout=10) and shell.status == "0"
                shell.run("(Get-Location).Path")
                assert await shell.wait_idle(timeout=10)
                assert Path(shell.text.strip()) == target, shell.text
        finally:
            shell.close()
            await shell.wait_closed()
    print("PASS: test_drive_cwd")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def test_remove(tmp):
    code, out, err = cli(["plugins", "remove", "gdragon/windows"], tmp)
    assert code == 0, (out, err)
    assert not (Path(tmp) / "config/.a0lite/plugins/gdragon/windows").exists()
    print("PASS: test_remove")


def main():
    tmp = bootstrap()
    tests = [
        lambda: test_plugins_list(tmp),
        lambda: test_wincheck(tmp),
        lambda: test_sessions(tmp),
        lambda: test_restart(tmp),
        lambda: run_async(test_drive_cwd()),
        lambda: test_remove(tmp),
    ]
    names = [
        "test_plugins_list",
        "test_wincheck",
        "test_sessions",
        "test_restart",
        "test_drive_cwd",
        "test_remove",
    ]

    passed = 0
    failed = 0
    for name, test in zip(names, tests, strict=True):
        try:
            test()
            passed += 1
        except Exception as e:
            failed += 1
            import traceback
            print(f"FAIL: {name}")
            traceback.print_exc()

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

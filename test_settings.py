"""
test_settings.py — Tests for config.save via the installed plugin, cross-process
locking, exception lock release, and wincheck CLI.

Run with:
    python -I -B -X utf8 test_settings.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import a0lite

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(a0lite.__path__))))


# ---------------------------------------------------------------------------
# Bootstrap: create temp A0LITE_HOME, copy plugin files, chdir, load extensions
# ---------------------------------------------------------------------------

_TMPDIR = None
_CWD = None


def bootstrap():
    """Set up isolated A0LITE_HOME and load extensions."""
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
# Test: config.save via installed plugin writes to disk
# ---------------------------------------------------------------------------

def test_config_save():
    """config.save persists a key through the plugin's locked() hook."""
    from core import config

    config.save({"test_key": "test_value"})

    config_file = config.closest() / "config.json"
    assert config_file.is_file(), f"config.json not created at {config_file}"

    disk = json.loads(config_file.read_text(encoding="utf-8"))
    assert disk.get("test_key") == "test_value", f"Expected test_key, got {disk!r}"
    print("PASS: test_config_save")


# ---------------------------------------------------------------------------
# Test: exception inside locked() releases the lock
# ---------------------------------------------------------------------------

def test_exception_releases_lock():
    """After an exception in a locked() block, the lock is free for the next acquirer."""
    from core import config

    # First: raise inside locked
    try:
        with config.locked():
            raise RuntimeError("boom")
    except RuntimeError:
        pass

    # Second: should succeed immediately (lock was released)
    with config.locked():
        pass  # acquired without timeout

    print("PASS: test_exception_releases_lock")


# ---------------------------------------------------------------------------
# Test: two concurrent native processes adding independent keys
# ---------------------------------------------------------------------------

_WORKER_SCRIPT = r"""
import json, os, sys, time
from pathlib import Path

home = sys.argv[1]
role = sys.argv[2]
count = int(sys.argv[3])
os.environ["A0LITE_HOME"] = home

a0lite_path = sys.argv[4]
sys.path.insert(0, a0lite_path)

from core import extensions
extensions.load([])

from core import config

for i in range(count):
    config.save({role + "_key" + str(i): role + "_val" + str(i)})
    # Small pause to increase contention
    time.sleep(0.01)

print(role + " done")
"""


def test_concurrent_writes():
    """Two concurrent processes each add independent keys; both survive."""
    count = 20
    home = _TMPDIR
    a0lite_path = str(next(iter(a0lite.__path__)))

    # Ensure clean config.json
    cfg_file = Path(home) / "config" / ".a0lite" / "config.json"
    if cfg_file.exists():
        cfg_file.unlink()

    procs = []
    for role in ("alpha", "beta"):
        p = subprocess.Popen(
            [
                sys.executable, "-I", "-B", "-X", "utf8",
                "-c", _WORKER_SCRIPT,
                home, role, str(count), a0lite_path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=home,
        )
        procs.append(p)

    for p in procs:
        stdout, stderr = p.communicate(timeout=60)
        assert p.returncode == 0, f"Process failed (rc={p.returncode}): {stderr.decode()!r}"
        assert b"done" in stdout, f"Expected 'done' in stdout, got {stdout!r}"

    # Verify both sets of keys survived
    disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    for role in ("alpha", "beta"):
        for i in range(count):
            key = role + "_key" + str(i)
            val = role + "_val" + str(i)
            assert key in disk, f"Missing {key} after concurrent writes"
            assert disk[key] == val, f"Wrong value for {key}: {disk[key]!r}"

    print("PASS: test_concurrent_writes")


# ---------------------------------------------------------------------------
# Test: wincheck via actual CLI in temp working dir
# ---------------------------------------------------------------------------

def test_wincheck_cli():
    """a0lite wincheck prints os.name=nt from the installed plugin."""
    result = subprocess.run(
        [sys.executable, "-m", "a0lite", "wincheck"],
        capture_output=True,
        cwd=_TMPDIR,
        timeout=30,
        env={**os.environ, "A0LITE_HOME": _TMPDIR},
    )
    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")
    assert result.returncode == 0, f"wincheck failed (rc={result.returncode}): {stderr!r}"
    assert "os.name=nt" in stdout, f"Expected 'os.name=nt' in output, got {stdout!r}"
    assert "Windows plugin loaded" in stdout, f"Missing plugin message, got {stdout!r}"
    print("PASS: test_wincheck_cli")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    tests = [
        test_config_save,
        test_exception_releases_lock,
        test_concurrent_writes,
        test_wincheck_cli,
    ]
    bootstrap()
    passed = 0
    failed = 0
    for test in tests:
        try:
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

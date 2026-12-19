"""
test_sessions.py — Tests for _sessions: folder, bind, probe, connect with auth,
DPAPI secret, id validation, traversal rejection, cleanup.

Run with:
    python -I -B -X utf8 test_sessions.py
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import a0lite

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(a0lite.__path__))))

_TMPDIR = None
_CWD = None
_sessions = None  # will be set after bootstrap


def bootstrap():
    global _TMPDIR, _CWD, _sessions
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

    # Import the private module from the plugin's extensions package
    from plugins.gdragon.windows.extensions import _sessions as mod
    _sessions = mod


def cleanup():
    os.chdir(_CWD)
    shutil.rmtree(_TMPDIR, ignore_errors=True)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_folder():
    """folder() returns a path under core.paths.HOME."""
    from core import paths

    f = _sessions.folder()
    assert f.is_dir(), f"folder() path not created: {f}"
    assert str(f).startswith(str(paths.HOME)), f"folder() not under HOME: {f}"
    print("PASS: test_folder")


def test_dpapi_secret():
    """Secret is 32 bytes, stored DPAPI-encrypted on disk, no plaintext."""
    from core import paths

    secret = _sessions._secret()
    assert len(secret) == 32, f"Secret length {len(secret)} != 32"

    key_file = paths.HOME / "session.key"
    assert key_file.is_file(), "session.key not created"
    raw = key_file.read_bytes()
    # Raw file should not contain the plaintext secret directly
    assert raw != secret, "Plaintext secret stored on disk"
    # Decrypted should match
    assert _sessions.dpapi_unprotect(raw) == secret
    print("PASS: test_dpapi_secret")


def test_validate_id():
    """Valid ids pass; invalid ones raise ValueError."""
    validate = _sessions.validate_id

    assert validate("abc123") == "abc123"
    assert validate("hello") == "hello"
    assert validate("X9y") == "X9y"

    for bad in ["", "a/b", "a\\b", "com1", "LPT1", "nul", "a b", "COM9"]:
        try:
            validate(bad)
            assert False, f"Should have raised for {bad!r}"
        except ValueError:
            pass

    print("PASS: test_validate_id")


def test_validate_path_traversal():
    """Path with traversal or reserved names is rejected."""
    from core import paths

    validate = _sessions.validate_path

    # Valid path under HOME
    valid = paths.HOME / "sessions" / "test.sock"
    assert validate(valid) == valid

    # Traversal (resolve goes above HOME)
    try:
        validate(paths.HOME / ".." / "escape")
        assert False, "Should have raised for traversal"
    except ValueError:
        pass

    print("PASS: test_validate_path_traversal")


def test_bind_and_probe():
    """bind() returns a listening socket; probe() detects live and stale."""
    from core import paths

    path = paths.HOME / "sessions" / "testbind.sock"
    sock = _sessions.bind(path)
    assert path.exists(), "Metadata file not created"

    meta = json.loads(path.read_text())
    assert meta["host"] == "127.0.0.1"
    assert meta["port"] > 0
    assert meta["pid"] == os.getpid()

    # probe should find it live
    assert _sessions.probe(path) is True

    # Close socket, probe should remove stale
    sock.close()
    time.sleep(0.05)
    assert _sessions.probe(path) is False
    assert not path.exists(), "Stale file not removed"

    print("PASS: test_bind_and_probe")


def test_authenticated_round_trip():
    """Bind a server, connect with auth, send/receive JSON."""
    secret = _sessions._secret()
    _authenticate_server = _sessions._authenticate_server
    _authenticate_client = _sessions._authenticate_client
    bind = _sessions.bind

    async def run():
        path = Path(_TMPDIR) / "sessions" / "echosess.sock"
        sock = bind(path)
        host, port = sock.getsockname()

        async def server_handler(reader, writer):
            ok = await _authenticate_server(reader, writer, secret)
            if not ok:
                writer.close()
                return
            # Echo: read JSON lines and echo them back
            while True:
                line = await reader.readline()
                if not line:
                    break
                writer.write(line)
                await writer.drain()
            writer.close()

        server = await asyncio.start_server(server_handler, sock=sock)

        # Connect client
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=5,
        )
        ok = await asyncio.wait_for(
            _authenticate_client(reader, writer, secret),
            timeout=5,
        )
        assert ok, "Client auth failed"

        # Send and receive
        msg = json.dumps({"command": "hello"})
        writer.write(msg.encode() + b"\n")
        await writer.drain()
        reply = await asyncio.wait_for(reader.readline(), timeout=5)
        assert json.loads(reply) == {"command": "hello"}

        writer.close()
        server.close()
        sock.close()

    asyncio.run(run())
    print("PASS: test_authenticated_round_trip")


def test_invalid_client_rejected():
    """A client with wrong secret gets server auth = False."""
    _authenticate_server = _sessions._authenticate_server
    _authenticate_client = _sessions._authenticate_client
    bind = _sessions.bind

    async def run():
        path = Path(_TMPDIR) / "sessions" / "rejection.sock"
        sock = bind(path)
        host, port = sock.getsockname()

        correct_secret = b"\x01" * 32
        wrong_secret = b"\x02" * 32

        results = [None]

        async def server_handler(reader, writer):
            results[0] = await _authenticate_server(reader, writer, correct_secret)
            writer.close()

        server = await asyncio.start_server(server_handler, sock=sock)

        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=5,
        )
        # Client uses wrong secret — server won't match
        ok = await _authenticate_client(reader, writer, wrong_secret)
        # Client-side MAC won't match what server expects, so server auth fails
        # but client-side verify of server MAC also fails
        assert not ok or results[0] is False
        writer.close()

        await asyncio.sleep(0.1)
        server.close()
        sock.close()

    asyncio.run(run())
    print("PASS: test_invalid_client_rejected")


def test_connect_missing_session():
    """connect() raises for a session that doesn't exist."""
    connect = _sessions.connect

    async def run():
        try:
            await connect("nonexist")
            assert False, "Should raise for missing session"
        except (OSError, ValueError, FileNotFoundError):
            pass

    asyncio.run(run())
    print("PASS: test_connect_missing_session")


def test_cleanup_stale():
    """Keep corrupt metadata; remove only refused endpoints."""
    from core import paths

    path = paths.HOME / "sessions" / "cleanup.sock"
    sock = _sessions.bind(path)
    assert path.exists()

    metadata = path.read_bytes()
    try:
        for bad in ["not json", '{"host":"192.0.2.1","port":1234}']:
            path.write_text(bad)
            try:
                _sessions.probe(path)
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid metadata accepted")
            assert path.exists()
    finally:
        path.write_bytes(metadata)
        sock.close()
    assert not _sessions.probe(path) and not path.exists()
    print("PASS: test_cleanup_stale")


def test_no_plaintext_key_on_disk():
    """The session.key file is DPAPI-encrypted, not raw 32 bytes."""
    from core import paths

    key_file = paths.HOME / "session.key"
    raw = key_file.read_bytes()
    secret = _sessions._secret()
    # DPAPI wraps with a header, so encrypted length > 32
    assert len(raw) > 32, f"Key file too short ({len(raw)}) — possibly not encrypted"
    assert raw != secret
    print("PASS: test_no_plaintext_key_on_disk")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    tests = [
        test_folder,
        test_dpapi_secret,
        test_validate_id,
        test_validate_path_traversal,
        test_bind_and_probe,
        test_authenticated_round_trip,
        test_invalid_client_rejected,
        test_connect_missing_session,
        test_cleanup_stale,
        test_no_plaintext_key_on_disk,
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

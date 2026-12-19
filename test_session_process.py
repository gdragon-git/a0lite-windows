"""
test_session_process.py — Tests for session IPC across parent/child processes:
parent claims, listens, child connects, duplicate claim raises, bogus auth rejected, leave removes socket.

Run with:
    python -I -B -X utf8 test_session_process.py
"""

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

import a0lite

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(a0lite.__path__))))


def setup_env(tmpdir: Path) -> None:
    """Install the plugin into the temp home and set A0LITE_HOME."""
    target = tmpdir / "config" / ".a0lite" / "plugins" / "gdragon" / "windows"
    target.mkdir(parents=True)
    shutil.copy(KIT / "plugin.json", target)
    shutil.copytree(
        KIT / "extensions",
        target / "extensions",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    os.environ["A0LITE_HOME"] = str(tmpdir)


async def parent_test() -> None:
    """Parent server: claim, listen, run child that connects and verifies."""
    from core import extensions
    extensions.load([])

    from extensions import session

    # Claim the session
    session.claim("abc123")
    assert session.listener is not None
    assert session.listening is not None

    # Start the server
    server = await asyncio.start_server(
        session.answer, sock=session.listener, limit=session.LIMIT
    )
    session.server = server

    # Launch child process to test the client side
    child_script = f"""
import asyncio
import os
import sys
from pathlib import Path

kit = Path(r'{KIT}')
sys.path.insert(0, str(next(iter(__import__('a0lite').__path__))))

async def child_main():
    from core import extensions
    extensions.load([])

    from extensions import session
    from plugins.gdragon.windows.extensions import _sessions

    # Verify session.running sees our own session
    assert session.running("abc123"), "session.running('abc123') failed in child"

    # Duplicate claim raises RuntimeError
    try:
        session.claim("abc123")
        assert False, "Duplicate claim should have raised"
    except RuntimeError as e:
        assert "open in another session" in str(e), f"Wrong error: {{e}}"

    alias = _sessions.file_path("other123")
    alias.write_bytes(_sessions.file_path("abc123").read_bytes())
    try:
        await session.connect("other123")
        raise AssertionError("Wrong session id authenticated")
    except PermissionError:
        pass
    finally:
        alias.unlink()
    # Connect to parent's session
    reader, writer = await session.connect("abc123")
    assert reader is not None
    assert writer is not None

    # Send a simple message and verify reply (use a real command)
    import json
    writer.write(json.dumps({{"command": "wincheck"}}).encode() + b"\\n")
    await writer.drain()
    reply_line = await asyncio.wait_for(reader.readline(), timeout=5)
    reply = json.loads(reply_line)
    assert reply["code"] == 0, f"Unexpected reply code: {{reply}}"
    assert "Windows plugin loaded" in reply.get("output", ""), f"Unexpected output: {{reply}}"

    # Close writer
    writer.close()

    # Test bogus auth: read 16-byte nonce, send 48 zero bytes, expect EOF
    _NONCE_LEN = 16
    _HMAC_LEN = 32

    # Open raw connection (not through connect())
    path = _sessions.file_path("abc123")
    host, port = _sessions.endpoint(path)

    raw_reader, raw_writer = await asyncio.open_connection(host, port)

    # Read server nonce
    server_nonce = await raw_reader.readexactly(_NONCE_LEN)

    # Send 48 zero bytes (16-byte nonce + 32-byte MAC, all zeros)
    raw_writer.write(b"\\x00" * (_NONCE_LEN + _HMAC_LEN))
    await raw_writer.drain()
    # Keep the client open. Only the server may terminate this handshake.
    try:
        data = await asyncio.wait_for(raw_reader.read(100), timeout=2)
        assert data == b"", "server responded to an invalid MAC"
    except ConnectionResetError:
        pass
    finally:
        raw_writer.close()

if __name__ == "__main__":
    asyncio.run(child_main())
"""

    # Write child script to temp file
    tmpdir = Path(os.environ["A0LITE_HOME"])
    child_file = tmpdir / "child_test.py"
    child_file.write_text(child_script)

    # Run child
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-B", "-X", "utf8", str(child_file),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=10)

    stdout_text = stdout.decode()
    stderr_text = stderr.decode()

    if proc.returncode != 0:
        print("STDERR:", stderr_text)
        raise AssertionError(f"Child process failed with code {proc.returncode}")

    # Parent: leave and verify socket gone
    sock_path = Path(os.environ["A0LITE_HOME"], "sessions", "abc123.sock")
    assert sock_path.exists(), "Socket should exist before leave"

    session.leave()

    assert session.listening is None
    assert session.listener is None
    assert session.server is None
    assert not sock_path.exists(), f"Socket file should be gone after leave: {sock_path}"

    # Cleanup
    child_file.unlink(missing_ok=True)
    await server.wait_closed()

    print("PASS: test_session_process")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        setup_env(Path(tmp))
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            asyncio.run(parent_test())
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    main()

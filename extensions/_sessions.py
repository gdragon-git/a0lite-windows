"""Windows session transport: TCP on 127.0.0.1 with a DPAPI-protected secret and HMAC-SHA256 mutual auth.

Each session listens on one private endpoint under A0LITE_HOME: its metadata — host, port and pid — is a JSON file
the same way a Unix socket is claimed. A connection starts with a handshake: both sides send a nonce, each proves it
holds the secret with its own labelled HMAC-SHA256, and only an authenticated peer is answered. A client verifies
the server's MAC too, so the session it talks to is the one it asked for. The secret itself is 32 random bytes,
kept DPAPI-encrypted (user scope) in `session.key`, never in the clear and never over the wire.
"""

import asyncio
import ctypes
import ctypes.wintypes
import hashlib
import hmac
import json
import os
import secrets
import socket
from pathlib import Path

from core import paths

AUTH_TIMEOUT = 3.0  # seconds one side of the handshake may take
_NONCE_LEN = 16
_HMAC_LEN = 32  # SHA-256 digest size
_CLIENT_LABEL = b"client"
_SERVER_LABEL = b"server"
_SUFFIX = ".sock"
_RESERVED = {  # Windows device names, so a session is never named after one
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}

# --------------------------------------------------------------------------- DPAPI, user scope


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


class _MIB_TCPROW_OWNER_PID(ctypes.Structure):
    _fields_ = [
        ("dwState", ctypes.wintypes.DWORD),
        ("dwLocalAddr", ctypes.wintypes.DWORD),
        ("dwLocalPort", ctypes.wintypes.DWORD),
        ("dwRemoteAddr", ctypes.wintypes.DWORD),
        ("dwRemotePort", ctypes.wintypes.DWORD),
        ("dwOwningPid", ctypes.wintypes.DWORD),
    ]


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)

_crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB),
    ctypes.c_wchar_p,
    ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.wintypes.DWORD,
    ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptProtectData.restype = ctypes.wintypes.BOOL

_crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB),
    ctypes.POINTER(ctypes.c_wchar_p),
    ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.wintypes.DWORD,
    ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptUnprotectData.restype = ctypes.wintypes.BOOL

_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p

_iphlpapi.GetExtendedTcpTable.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.wintypes.DWORD),
    ctypes.wintypes.BOOL,
    ctypes.wintypes.ULONG,
    ctypes.c_int,
    ctypes.wintypes.ULONG,
]
_iphlpapi.GetExtendedTcpTable.restype = ctypes.wintypes.DWORD


def _blob(data: bytes) -> _DATA_BLOB:
    buf = ctypes.create_string_buffer(data, len(data))
    return _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))


def dpapi_protect(plaintext: bytes) -> bytes:
    """Encrypt bytes with Windows DPAPI (user scope)."""
    blob = _blob(plaintext)
    out = _DATA_BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def dpapi_unprotect(ciphertext: bytes) -> bytes:
    """Decrypt bytes with Windows DPAPI (user scope)."""
    blob = _blob(ciphertext)
    out = _DATA_BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def _load_or_create_secret() -> bytes:
    """Load the DPAPI-encrypted secret or create it: 32 random bytes, written encrypted atomically."""
    path = paths.HOME / "session.key"
    if path.is_file():
        return dpapi_unprotect(path.read_bytes())

    secret = secrets.token_bytes(32)
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp = path.parent / f"session.key.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    try:
        tmp.write_bytes(dpapi_protect(secret))
        try:
            os.rename(str(tmp), str(path))
        except FileExistsError:
            # Rename race on Windows (os.rename fails if dest exists); winner already wrote it
            tmp.unlink(missing_ok=True)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise

    # Reload, in case we lost the race or it's already there
    return dpapi_unprotect(path.read_bytes())


def _secret() -> bytes:
    global _CACHED_SECRET
    if "_CACHED_SECRET" not in globals():
        _CACHED_SECRET = _load_or_create_secret()
    return _CACHED_SECRET


# --------------------------------------------------------------------------- ids and paths


def folder() -> Path:
    """Private directory of this instance's session endpoints, under A0LITE_HOME."""
    path = paths.HOME / "sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def validate_id(id_str: str) -> str:
    """An id is alphanumeric and never a reserved Windows device name."""
    if not id_str or not id_str.isalnum():
        raise ValueError(f"Invalid session id: {id_str!r}")
    if id_str.lower() in _RESERVED:
        raise ValueError(f"Reserved device name: {id_str!r}")
    return id_str


def file_path(id_str: str) -> Path:
    """The endpoint metadata of a session id."""
    validate_id(id_str)
    return folder() / f"{id_str}{_SUFFIX}"


_endpoint: Path | None = None  # this session's endpoint, remembered at claim so exit can remove it


def validate_path(path: Path) -> Path:
    if path.suffix != _SUFFIX or path.parent != folder():
        raise ValueError("Invalid session path")
    validate_id(path.stem)
    if path.is_symlink() or path.resolve().parent != folder().resolve():
        raise ValueError("Unexpected session link")
    return path


def endpoint(path: Path):
    data = json.loads(validate_path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("host") != "127.0.0.1":
        raise ValueError("Not a loopback endpoint")
    port = data.get("port")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    return ("127.0.0.1", port)


def probe(path: Path) -> bool:
    """Check the socket is alive AND that the PID matches the owner of the listening port."""
    try:
        target = endpoint(path)
    except FileNotFoundError:
        return False

    data = json.loads(validate_path(path).read_text(encoding="utf-8"))
    expected_pid = data.get("pid")
    _, port = target

    # No connect or handshake while A0lite holds the instance lock.
    size = ctypes.wintypes.DWORD(0)
    table = None
    for _ in range(5):
        rc = _iphlpapi.GetExtendedTcpTable(
            table, ctypes.byref(size), False, socket.AF_INET, 3, 0)
        if rc == 122:  # ERROR_INSUFFICIENT_BUFFER, including concurrent growth
            table = ctypes.create_string_buffer(size.value)
            continue
        if rc:
            raise ctypes.WinError(rc)
        break
    else:
        raise OSError("Could not snapshot TCP listeners")
    count = ctypes.wintypes.DWORD.from_buffer(table).value
    rows = (_MIB_TCPROW_OWNER_PID * count).from_buffer(table, 4)
    loopback = int.from_bytes(socket.inet_aton("127.0.0.1"), "little")
    for row in rows:
        if (row.dwLocalAddr == loopback and socket.ntohs(row.dwLocalPort & 65535) == port
                and type(expected_pid) is int and expected_pid > 0 and row.dwOwningPid == expected_pid):
            return True
    path.unlink(missing_ok=True)
    return False


def bind(path: Path) -> socket.socket:
    """Listen on an ephemeral 127.0.0.1 port, exclusively, and publish the metadata atomically."""
    path = validate_path(path)
    folder().mkdir(parents=True, exist_ok=True)
    _secret()  # create under the existing claim lock before publishing
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)  # no takeover of a live port
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        sock.setblocking(False)
    except OSError:
        sock.close()
        raise
    host, port = sock.getsockname()
    tmp = path.parent / f"{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    try:
        tmp.write_text(json.dumps({"host": host, "port": port, "pid": os.getpid()}), encoding="utf-8")
        os.rename(tmp, path)
    except OSError:
        sock.close()
        tmp.unlink(missing_ok=True)
        raise
    return sock


# --------------------------------------------------------------------------- the handshake


def _compute_mac(key: bytes, label: bytes, client_nonce: bytes, server_nonce: bytes) -> bytes:
    """Labelled HMAC-SHA256 over both nonces: each side proves its own direction."""
    return hmac.new(key, label + client_nonce + server_nonce, hashlib.sha256).digest()


def _session_id_key(secret: bytes, id_str: str) -> bytes:
    """Bind session ID to the key by deriving an HMAC over its UTF8 bytes."""
    return hmac.new(secret, id_str.encode("utf-8"), hashlib.sha256).digest()


async def _authenticate_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, secret: bytes) -> bool:
    """Send the server nonce, verify the client's proof, then send our own."""
    server_nonce = secrets.token_bytes(_NONCE_LEN)
    writer.write(server_nonce)
    await writer.drain()
    client_nonce = await reader.readexactly(_NONCE_LEN)
    client_mac = await reader.readexactly(_HMAC_LEN)
    if not hmac.compare_digest(client_mac, _compute_mac(secret, _CLIENT_LABEL, client_nonce, server_nonce)):
        return False
    writer.write(_compute_mac(secret, _SERVER_LABEL, client_nonce, server_nonce))
    await writer.drain()
    return True


async def _authenticate_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, secret: bytes) -> bool:
    """Send our nonce and proof, and verify the server's. A peer that closes without its MAC failed us."""
    server_nonce = await reader.readexactly(_NONCE_LEN)
    client_nonce = secrets.token_bytes(_NONCE_LEN)
    writer.write(client_nonce)
    writer.write(_compute_mac(secret, _CLIENT_LABEL, client_nonce, server_nonce))
    await writer.drain()
    try:
        server_mac = await reader.readexactly(_HMAC_LEN)
    except asyncio.IncompleteReadError:
        return False
    return hmac.compare_digest(server_mac, _compute_mac(secret, _SERVER_LABEL, client_nonce, server_nonce))


async def connect(id_str: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a connection to a running session and authenticate both ways."""
    from extensions import session

    path = file_path(id_str)
    if not path.exists():
        raise OSError(f"No session file for {id_str!r}")
    host, port = endpoint(path)

    secret = _secret()
    derived_key = _session_id_key(secret, id_str)

    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port, limit=session.LIMIT), timeout=AUTH_TIMEOUT
        )
    except (asyncio.TimeoutError, OSError):
        raise OSError(f"The session {id_str!r} does not answer on {host}:{port}")
    try:
        if not await asyncio.wait_for(_authenticate_client(reader, writer, derived_key), timeout=AUTH_TIMEOUT):
            writer.close()
            raise PermissionError(f"Authentication failed for session {id_str!r}")
    except BaseException:
        writer.close()
        raise
    return reader, writer


async def _authenticated_answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """One connection from outside: authenticate first, then answer as session.answer does."""
    from extensions import session  # here, as the hook names the module the same way

    secret = _secret()
    id_str = session.listening.stem
    derived_key = _session_id_key(secret, id_str)

    try:
        ok = await asyncio.wait_for(_authenticate_server(reader, writer, derived_key), timeout=AUTH_TIMEOUT)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, OSError):
        writer.close()
        return
    if ok:
        await _original_answer(reader, writer)
    else:
        writer.close()


_installed = False


def install(session_module) -> None:
    """Make the session listen and connect authenticated: wraps session.answer."""
    global _installed, _original_answer
    if _installed:
        return
    _original_answer = session_module.answer
    session_module.answer = _authenticated_answer
    _installed = True

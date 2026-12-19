"""
extensions/_shell.py — Native Windows persistent PowerShell shell for A0 Lite.

Implements create_shell() factory returning a Shell object backed by a single
long-lived pwsh process with stdin/stdout pipes and stderr merged.
"""

import asyncio
import base64
import ctypes
import ctypes.wintypes
import os
import secrets
from collections import deque
import subprocess
import threading
import time
from typing import Optional

from pathlib import Path
import re
import sys


def safe_exe(path, name):
    if not path.is_absolute() or path.name.lower() != name:
        return None
    try:
        cwd = Path.cwd().resolve()
        resolved = path.resolve(strict=True)
        if (resolved.name.lower() == name and resolved.is_file()
                and not path.is_relative_to(cwd) and not resolved.is_relative_to(cwd)):
            return resolved
    except (ValueError, OSError, RuntimeError):
        pass
    return None


def powershell():
    override = os.environ.get("A0LITE_PWSH_EXE")
    candidates = [Path(override)] if override else [
        Path(os.environ.get("ProgramFiles", "")) / "PowerShell/7/pwsh.exe",
        *(Path(item.strip('"')) / "pwsh.exe" for item in os.get_exec_path() if item),
    ]
    for path in candidates:
        if exe := safe_exe(path, "pwsh.exe"):
            return str(exe)
    raise FileNotFoundError("PowerShell 7 unavailable outside the working tree. Set A0LITE_PWSH_EXE.")


def child_env(source):
    env = source.copy()
    # Standalone shell tests have no A0lite configuration.
    if "core.config" in sys.modules:
        from core import config
        for name, provider in config.load().get("providers", {}).items():
            key = provider.get("key", "$" + re.sub(r"\W", "_", name).upper() + "_API_KEY")
            if isinstance(key, str) and key.startswith("$"):
                for variable in list(env):
                    if variable.casefold() == key[1:].casefold():
                        del env[variable]
    return env


MAX_BUFFER = 1024 * 1024

# ---------------------------------------------------------------------------
# Windows Job Object — typed ctypes APIs for kill-on-close semantics
# ---------------------------------------------------------------------------

JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", ctypes.c_ulong),
        ("_padding", ctypes.c_ulong),  # explicit padding for 8-byte alignment
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_ulong),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_ulong),
        ("SchedulingClass", ctypes.c_ulong),
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_kernel32.CreateJobObjectW.restype = ctypes.wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = [
    ctypes.wintypes.LPVOID,
    ctypes.wintypes.LPCWSTR,
]

_kernel32.OpenProcess.restype = ctypes.wintypes.HANDLE
_kernel32.OpenProcess.argtypes = [
    ctypes.wintypes.DWORD,
    ctypes.wintypes.BOOL,
    ctypes.wintypes.DWORD,
]

_kernel32.SetInformationJobObject.restype = ctypes.wintypes.BOOL
_kernel32.SetInformationJobObject.argtypes = [
    ctypes.wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_ulong,
]

_kernel32.AssignProcessToJobObject.restype = ctypes.wintypes.BOOL
_kernel32.AssignProcessToJobObject.argtypes = [
    ctypes.wintypes.HANDLE,
    ctypes.wintypes.HANDLE,
]

_kernel32.CloseHandle.restype = ctypes.wintypes.BOOL
_kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]

# JOBOBJECTINFOCLASS enum values
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


_INVALID_HANDLE_VALUE = ctypes.wintypes.HANDLE(-1).value


def _create_job() -> Optional[ctypes.wintypes.HANDLE]:
    """Create a Job Object with KILL_ON_JOB_CLOSE. Returns handle or None."""
    handle = _kernel32.CreateJobObjectW(None, None)
    if not handle or handle == _INVALID_HANDLE_VALUE:
        return None
    return handle


PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001


def _assign_process(job: ctypes.wintypes.HANDLE, pid: int) -> bool:
    """Assign a process (by pid) to the job. Returns True on success."""
    proc = _kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
    if not proc:
        return False
    try:
        return bool(_kernel32.AssignProcessToJobObject(job, proc))
    finally:
        _kernel32.CloseHandle(proc)


def _set_kill_on_close(job: ctypes.wintypes.HANDLE) -> bool:
    """Configure the job so that closing its last handle kills all processes."""
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    return bool(
        _kernel32.SetInformationJobObject(
            job,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
    )


class Shell:
    """Persistent pwsh -NoProfile -NonInteractive -Command - shell."""

    def __init__(self) -> None:
        self.turn: asyncio.Lock = asyncio.Lock()
        self.started: bool = False
        self.busy: bool = False
        self.background: bool = False
        self.command: str = ""
        self.text: str = ""
        self.pending: str = ""
        self.since: float = 0
        self.status: str = "0"

        self._proc: Optional[subprocess.Popen] = None
        self._job: Optional[ctypes.wintypes.HANDLE] = None
        self._chunks = deque()
        self._queued = 0
        self._dropped = False
        self._tail = b""
        self._lock: threading.Lock = threading.Lock()
        self._reader_thread: Optional[threading.Thread] = None
        self._markers: list = []  # marker strings in order

        # Private per-shell PowerShell variable names, allocated once and
        # reused across commands (cleared to $null after each use) so the slow
        # Remove-Variable cmdlet is not invoked per command.
        self._old_var = "__a0_old_" + secrets.token_hex(8)
        self._status_var = "__a0_st_" + secrets.token_hex(8)

        # Randomly named parameters for the private helper function so they
        # never clobber user variables $b64 or $m.
        self._b64_param = "__a0_b64_" + secrets.token_hex(8)
        self._m_param = "__a0_m_" + secrets.token_hex(8)

        # Name of the private global PowerShell helper function.
        self._helper_fn = "__a0_exec_" + secrets.token_hex(8)

        # Per-shell notification: thread-safe coalesced wake on data/EOF.
        # Event is created lazily (or when an event loop exists) so that
        # Shell construction without a running loop also works.
        self._activity_event: Optional[asyncio.Event] = None
        self._activity_loop: Optional[asyncio.AbstractEventLoop] = None
        self._eof: bool = False
        self._wake_pending: bool = False

        self._start()

    def _get_event(self) -> asyncio.Event:
        """Return or create the activity event on the current event loop."""
        loop = asyncio.get_running_loop()
        with self._lock:
            if self._activity_loop is not loop:
                self._activity_event = asyncio.Event()
                self._activity_loop = loop
                self._wake_pending = False
            return self._activity_event

    def _wake(self) -> None:
        """Post at most one callback per shell at a time."""
        with self._lock:
            loop = self._activity_loop
            if loop is None or loop.is_closed() or self._wake_pending:
                return
            self._wake_pending = True
        try:
            loop.call_soon_threadsafe(self._fire_event, loop)
        except RuntimeError:
            with self._lock:
                if self._activity_loop is loop:
                    self._wake_pending = False

    def _fire_event(self, loop) -> None:
        with self._lock:
            if self._activity_loop is not loop:
                return
            self._wake_pending = False
            ev = self._activity_event
        ev.set()

    def _start(self) -> None:
        """Launch the persistent pwsh process inside a kill-on-close Job Object."""
        env = child_env(os.environ)
        self._spawn([powershell(), "-NoProfile", "-NonInteractive", "-Command", "-"], env)
        # --- Define the private global helper function once, as ONE physical line ---
        # The function uses randomly named parameters to avoid clobbering user $b64/$m.
        _b = self._b64_param
        _m = self._m_param
        _fn = self._helper_fn
        _ov = self._old_var
        _sv = self._status_var
        helper_line = (
            f"function global:{_fn} "
            f"{{ param(${_b},${_m}); "
            f"$global:LASTEXITCODE=0; "
            f"${_ov}=$null; "
            f"${_sv}=$null; "
            f"try {{ "
            f"if ($Error.Count -gt 0) {{ ${_ov}=$Error[0] }} "
            f". ([ScriptBlock]::Create("
            f"[Text.Encoding]::UTF8.GetString("
            f"[Convert]::FromBase64String(${_b})))) | Out-Host; "
            f"if ($null -eq ${_sv}) {{ "
            f"${_sv}=$global:LASTEXITCODE; "
            f"if (${_sv} -eq 0 -and $Error.Count -gt 0 -and $Error[0] -and "
            f"![object]::ReferenceEquals(${_ov},$Error[0])) {{ "
            f"${_sv}=1 }} }} "
            f"}} catch {{ [Console]::Error.WriteLine($_.Exception.Message); "
            f"${_sv}=1 }} "
            f"finally {{ "
            f'[Console]::Out.WriteLine([string]${_m} + [string]${_sv}); '
            f"${_b}=$null; ${_m}=$null; "
            f"${_sv}=$null; ${_ov}=$null }} }}\n"
        )
        self._proc.stdin.write(helper_line.encode("utf-8"))
        self._proc.stdin.flush()

        self._start_reader()

    def _spawn(self, argv, env):
        self._proc = subprocess.Popen(
            argv,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        # --- Job Object: create, configure, assign ---
        self._job = _create_job()
        if self._job is not None:
            if not _set_kill_on_close(self._job):
                # Configuration failed — fail closed: tear down
                _kernel32.CloseHandle(self._job)
                self._job = None
                self._proc.kill()
                self._proc.wait()
                raise OSError("Failed to configure Job Object limits")
            if not _assign_process(self._job, self._proc.pid):
                # Assignment failed — fail closed
                _kernel32.CloseHandle(self._job)
                self._job = None
                self._proc.kill()
                self._proc.wait()
                raise OSError("Failed to assign shell to Job Object")
        else:
            # Job object creation failed — fail closed
            self._proc.kill()
            self._proc.wait()
            raise OSError("Failed to create Job Object")

    def _start_reader(self):
        self._reader_thread = threading.Thread(
            target=self._reader_loop, args=(self._proc.stdout,), daemon=True
        )
        self._reader_thread.start()
        self.started = True

    def _reader_loop(self, stream) -> None:
        """Read in blocks, bounding memory while the caller is away."""
        while chunk := stream.read1(65536):
            with self._lock:
                self._chunks.append(chunk)
                self._queued += len(chunk)
                while self._queued > MAX_BUFFER:
                    self._queued -= len(self._chunks.popleft())
                    self._dropped = True
            self._wake()
        # EOF: signal readers so wait_activity unblocks
        with self._lock:
            self._eof = True
        self._wake()

    def run(self, command: str) -> None:
        if self.busy:
            raise RuntimeError("shell busy")
        self.command = command
        self.since = time.monotonic()
        self.busy = True
        self.text = self.pending = ""
        self._tail = b""
        marker = "__A0END_" + secrets.token_hex(16) + "__"
        self._markers.append(marker.encode())

        # Build the command + trailer
        _status = self._status_var
        trailer = (f"\nif ($?) {{ ${_status}=0 }} elseif ($global:LASTEXITCODE) "
                   f"{{ ${_status}=$global:LASTEXITCODE }} else {{ ${_status}=1 }}\n")
        encoded = base64.b64encode((command + trailer).encode()).decode()

        # Dot-source the helper function — persistent user variables/functions survive
        _fn = self._helper_fn
        ps = f'. {_fn} "{encoded}" "{marker}"\n'
        self._proc.stdin.write(ps.encode("utf-8"))
        self._proc.stdin.flush()

    def absorb(self) -> bool:
        with self._lock:
            if not self._chunks:
                return False
            chunks, dropped = self._chunks, self._dropped
            self._chunks = deque()
            self._queued, self._dropped = 0, False
        data = (b"" if dropped else self._tail) + b"".join(chunks)
        complete, sep, self._tail = data.rpartition(b"\n")
        if self._markers and sep:
            before, marker, after = complete.rpartition(self._markers[0])
            status, lf, rest = after.partition(b"\n")
            if marker and status.strip().lstrip(b"-").isdigit():
                self.status = status.strip().decode("ascii")
                self._markers.pop(0)
                self.busy = False
                complete = before + rest
                if not lf:
                    sep = b""
        if len(self._tail) > MAX_BUFFER:
            self._tail = self._tail[-MAX_BUFFER:]
            dropped = True
        text = self.text + (complete + sep).decode("utf-8", "replace").replace("\r\n", "\n")
        if len(text) > MAX_BUFFER or dropped:
            text = "[... output truncated ...]\n" + text[-MAX_BUFFER:]
        self.text = text
        self.pending = self._tail.decode("utf-8", "replace")
        return True

    def send(self, text: str) -> None:
        """Send raw text to stdin. Pass '\\x03' to terminate the shell."""
        assert self._proc and self._proc.stdin
        if text in ("\x03", "\x03\n"):
            self.close()
        else:
            self._proc.stdin.write(text.encode("utf-8"))
            self._proc.stdin.flush()

    def exited(self) -> Optional[int]:
        """Return None while alive; integer exit code once closed."""
        if self._proc is None:
            return 0
        return self._proc.poll()

    def _close_job(self) -> None:
        """Idempotent job handle close — triggers KILL_ON_JOB_CLOSE for entire tree."""
        job = getattr(self, "_job", None)
        if job is not None:
            if not _kernel32.CloseHandle(job):
                raise ctypes.WinError(ctypes.get_last_error())
            self._job = None

    def close(self) -> None:
        """Signal the whole job now and reap outside the event loop."""
        proc = self._proc
        if proc is None:
            return
        self._close_job()
        self._proc = None
        def reap():
            try:
                proc.stdin.close()
            except OSError:
                pass
            proc.wait()
        self._reaper_thread = threading.Thread(target=reap, daemon=True)
        self._reaper_thread.start()

    async def wait_closed(self):
        """Wait for a signalled process to release its working directory."""
        thread = getattr(self, "_reaper_thread", None)
        if thread is not None:
            await asyncio.to_thread(thread.join, 5)
            if thread.is_alive():
                raise TimeoutError("PowerShell is still exiting")

    async def wait_activity(self, timeout: float = 6.0) -> bool:
        """
        Wait for new data, EOF, or timeout.  Returns True if activity
        (data available or process exited) was detected, False on timeout.

        Lost-wakeup prevention: the event is cleared *before* checking the
        queue under lock, so any data arriving between the clear and the
        check will re-set the event (via _wake) and not be missed.
        """
        ev = self._get_event()
        deadline = time.monotonic() + timeout

        while True:
            # 1. Clear event
            ev.clear()

            # 2. Check for activity under lock (lost-wakeup prevention)
            with self._lock:
                has_data = bool(self._chunks)
                eof = self._eof

            if eof and not has_data and self.exited() is None:
                await asyncio.sleep(0.01)
            if has_data or eof:
                return True

            # 3. Wait for wake or timeout
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False

            try:
                await asyncio.wait_for(ev.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                # Final check — data may have arrived just as we timed out
                with self._lock:
                    if bool(self._chunks) or self._eof:
                        return True
                return False

    async def wait_idle(self, timeout: float = 6.0) -> bool:
        """
        Drain notifications until not busy, or the process has exited,
        or timeout.  Returns True if shell became idle or exited, False on timeout.
        """
        deadline = time.monotonic() + timeout
        while self.busy:
            self.absorb()
            if not self.busy:
                return True
            if self.exited() is not None:
                # Process terminated (e.g. after chr(3)); clear busy
                self.busy = False
                return True
            if time.monotonic() > deadline:
                return False
            await self.wait_activity(timeout=min(0.5, deadline - time.monotonic()))
        return True


def create_shell() -> Shell:
    """Factory: create a new persistent PowerShell shell."""
    return Shell()

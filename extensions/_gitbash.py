"""Persistent Git for Windows Bash using the shared Windows pipe and job backend."""
import os
from functools import cache
from pathlib import Path
import secrets
import shlex
import time

from ._shell import Shell, safe_exe, child_env


def _roots():
    override = os.environ.get("A0LITE_GIT_BASH_EXE")
    if override:
        path = Path(override)
        if path.is_absolute() and path.as_posix().lower().endswith("/usr/bin/bash.exe"):
            yield path.parents[2]
        return
    for key, suffix in (("ProgramFiles", "Git"), ("ProgramW6432", "Git"),
                        ("LOCALAPPDATA", "Programs/Git")):
        parent = Path(os.environ.get(key, ""))
        if parent.is_absolute():
            yield parent / suffix
    for item in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(item.strip('"'))
        if folder.is_absolute() and folder.name.lower() in ("cmd", "bin"):
            if folder.parent.name.lower() in ("usr", "mingw64", "mingw32"):
                yield folder.parent.parent
            else:
                yield folder.parent


@cache
def executable():
    """Keep the terminal schema and shell in sync for the life of the plugin."""
    return discover()


def discover():
    """Probe again after installation without switching an active session."""
    for root in dict.fromkeys(_roots()):
        bash = root / "usr/bin/bash.exe"
        if (safe_exe(bash, "bash.exe") and bash.with_name("msys-2.0.dll").is_file()
                and any((root / path).is_file() for path in
                        ("cmd/git.exe", "mingw64/bin/git.exe", "mingw32/bin/git.exe"))):
            return bash.resolve()
    return None


class GitBash(Shell):
    warm_command = ":"

    def _start(self):
        exe = executable()
        if exe is None or safe_exe(exe, "bash.exe") != exe:
            raise FileNotFoundError("Git for Windows Bash unavailable")
        env = child_env(os.environ)
        for name in ("BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "PROMPT_COMMAND"):
            env.pop(name, None)
        env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MSYS_NO_PATHCONV="1",
                   MSYSTEM="MINGW64", CHERE_INVOKING="1", HISTFILE="/dev/null",
                   LC_ALL="C.UTF-8", PAGER="cat", GIT_PAGER="cat")
        env["PATH"] = os.pathsep.join((str(exe.parent), str(exe.parents[2] / "mingw64/bin"), env["PATH"]))
        self._spawn([str(exe), "--noprofile", "--norc", "-s"], env)
        self._start_reader()
        # Never launch a Store alias. Keep a usable python3 selected by PATH.
        self.send(
            'if [[ -z "$(type -P python3)" || "$(type -P python3)" == */[Ww]indows[Aa]pps/* ]] '
            '|| [[ "$(type -P python3)" != /* ]] '
            '; then python3() { command python "$@"; }; fi\n'
        )

    def run(self, command):
        if self.busy:
            raise RuntimeError("shell busy")
        if "\0" in command:
            raise ValueError("NUL in shell command")
        marker = "__A0END_" + secrets.token_hex(16) + "__"
        # A single compound line keeps the status trailer away from stdin
        # reads. Single-quoting delays all expansion until eval in this shell.
        line = f"builtin eval -- {shlex.quote(command)}; builtin printf '{marker}%s\\n' \"$?\"\n"
        self.command = command
        self.since = time.monotonic()
        self.busy = True
        self.text = self.pending = ""
        self._tail = b""
        self._markers.append(marker.encode("ascii"))
        self.send(line)

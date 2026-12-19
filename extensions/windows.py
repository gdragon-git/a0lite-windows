import os
from functools import lru_cache

from core import paths, ui
from core.commands import command
from core.extensions import after, before, wrap


@lru_cache(maxsize=1)
def _stock_terminal_md() -> str:
    return (paths.ROOT / "prompts" / "terminal.md").read_text(encoding="utf-8").strip()


WINDOWS_TERMINAL_DESCRIPTION = """Persistent Windows PowerShell 7 in cwd. Use PowerShell syntax, not Bash.
Batch related steps in one call using ; or newlines. Read multiple files together with Get-Content. Use python, not python3. Sample large inputs and filter output.
Write multiline text using a literal here-string with delimiters on separate lines:
@'
text
'@ | Set-Content -Encoding utf8 file.txt
Parallel calls require distinct sessions. If still running, call the same session without a command to wait, or supply input. Ctrl+C (\\u0003) terminates the shell. Reset to start fresh. Background tasks notify on completion and end with the agent."""


GIT_BASH = False
if os.name == "nt" and os.environ.get("A0LITE_WINDOWS_SHELL", "").strip().lower() in ("", "auto", "git-bash"):
    from ._gitbash import executable

    GIT_BASH = executable() is not None

if os.name == "nt":
    import inspect
    import sys
    from extensions import terminal, session

    def validate(module, name, signatures):
        fn = getattr(module, name, None)
        if inspect.iscoroutinefunction(fn):
            params = inspect.signature(fn).parameters
            if tuple(params) in signatures and all(
                p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params.values()
            ):
                return
        raise RuntimeError(f"Incompatible A0lite interface: {module.__name__}.{name}")

    def check_interfaces():
        from core import VERSION
        if not VERSION.startswith("0.16."):
            raise RuntimeError("Native Windows 0.2.6 requires A0lite 0.16.x")
        validate(terminal, "follow", {("shell", "mode", "wait")})
        if inspect.signature(terminal.follow).parameters["wait"].default is not None:
            raise RuntimeError("Incompatible terminal.follow wait default")
        validate(session, "answer", {("reader", "writer")})
        acp = sys.modules.get("plugins.a0lite.acp.extensions.acp")
        if acp is not None:
            validate(acp, "lines", {()})

    @before("core.kernel.run", order=-1000)
    def ensure_compatible(call):
        check_interfaces()

    check_interfaces()

    @command("wincheck", "Check that the Windows plugin loaded")
    def wincheck(args: str) -> None:
        backend = "git-bash" if GIT_BASH else "pwsh"
        ui.write(f"Windows plugin loaded (os.name={os.name}) shell={backend}")


    @after("extensions.agent.sections", order=10)
    def git_bash_context(call):
        if GIT_BASH and not call.exception and "cwd" in call.result:
            call.result["cwd"] += (
                "\nThe terminal runs Git Bash on Windows. Use Bash commands only "
                "(ls, cat, sed), never PowerShell cmdlets. Use relative paths."
            )

    @after("extensions.tools.schemas")
    def windows_terminal_schema(call):
        """Preserve custom terminal instructions and unrelated tool schemas."""
        if GIT_BASH:
            return
        stock = _stock_terminal_md()
        for schema in call.result:
            tool = schema.get("function", {})
            if tool.get("name") == "terminal" and tool.get("description") == stock:
                tool["description"] = WINDOWS_TERMINAL_DESCRIPTION


    @before("core.config.locked")
    def locked(call):
        from ._locking import windows_lock

        call.result = windows_lock(paths.HOME)

    @before("extensions.session.folder")
    def session_folder(call):
        from ._sessions import folder

        call.result = folder(*call.args, **call.kwargs)

    @before("extensions.session.probe")
    def session_probe(call):
        from ._sessions import probe

        call.result = probe(*call.args, **call.kwargs)

    @before("extensions.session.bind")
    def session_bind(call):
        from extensions import session
        from . import _sessions

        if not _sessions._installed:
            _sessions.install(session)
        if session.answer is not _sessions._authenticated_answer:
            raise RuntimeError("Session authentication unavailable")
        call.result = _sessions.bind(*call.args, **call.kwargs)

    @before("extensions.session.connect")
    async def session_connect(call):
        from ._sessions import connect

        call.result = await connect(*call.args, **call.kwargs)

    @before("extensions.input.keyboard")
    def input_keyboard(call):
        from ._keyboard import keyboard

        call.result = keyboard(*call.args, **call.kwargs)

    @before("extensions.terminal.create_shell")
    def terminal_create_shell(call):
        from ._shell import create_shell
        from ._follow import install
        install()

        if GIT_BASH:
            from ._gitbash import GitBash
            call.result = GitBash()
        else:
            call.result = create_shell(*call.args, **call.kwargs)

    @before("core.ui.read")
    async def ui_read(call):
        """Redirected stdin on Windows: use to_thread instead of add_reader (Proactor lacks it)."""
        import asyncio
        import sys

        # Only handle the case where stdin is redirected (not a tty)
        if sys.stdin is sys.__stdin__ and not sys.stdin.isatty():
            line = await asyncio.to_thread(sys.stdin.readline)
            call.result = line.removesuffix("\n").removesuffix("\r") if line else None



    @wrap("core.kernel.run")
    async def close_before_event_loop(call, proceed):
        # The Windows Proactor cannot close listeners from the later atexit hook.
        from extensions import session
        try:
            return await proceed()
        finally:
            if session.listener is not None:
                session.leave()

    @before("core.kernel.run")
    def windows_acp_stdin(call):
        # A0lite 0.16.x lines() is module-local, not an extensible hook.
        import sys
        acp = sys.modules.get("plugins.a0lite.acp.extensions.acp")
        if acp is not None:
            from ._acp import lines
            acp.lines = lines

    @before("extensions.commands.restart", order=1000)
    def restart_windows(call):
        # Run after chat.stay has filled in resume arguments. Windows execve
        # emulation can lose the exit status when the venv launcher is replaced.
        import subprocess
        import sys
        from extensions import commands
        from core import config

        argv = call.args[0] if call.args else call.kwargs["argv"]
        commands.shutdown(True)
        child = subprocess.run([sys.executable, sys.argv[0], *argv], env=config.started)
        raise SystemExit(child.returncode)

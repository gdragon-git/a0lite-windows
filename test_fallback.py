"""Exercise automatic fallback with a simulated Windows launcher and no Git."""
import asyncio
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import a0lite

sys.path.insert(0, next(iter(a0lite.__path__)))


async def check():
    from core import extensions
    extensions.load([])
    from extensions import agent, terminal, tools
    from plugins.gdragon.windows.extensions import prewarm, windows

    assert not windows.GIT_BASH
    assert "Git Bash on Windows" not in agent.sections()["cwd"]
    schema = next(s["function"] for s in tools.schemas() if s["function"]["name"] == "terminal")
    assert schema["description"] == windows.WINDOWS_TERMINAL_DESCRIPTION

    async def turn():
        await asyncio.sleep(2)
        shell = terminal.create_shell()
        try:
            assert prewarm.metrics["claimed"]
            result = await terminal.call(shell, "Write-Output $PSVersionTable.PSVersion.Major", "", False)
            assert result.ok and result.text.strip() == "7", result
        finally:
            shell.close()
            await shell.wait_closed()

    await prewarm.overlap(None, turn)


if __name__ == "__main__":
    kit = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as home, patch.dict(os.environ):
        profile = Path(home) / "config/.a0lite"
        plugin = profile / "plugins/gdragon/windows"
        plugin.mkdir(parents=True)
        shutil.copy2(kit / "plugin.json", plugin)
        shutil.copytree(kit / "extensions", plugin / "extensions")
        (profile / "config.json").write_text('{"update":"off"}')
        fake = Path(home) / "System32"
        fake.mkdir()
        (fake / "bash.exe").touch()
        pwsh = Path(shutil.which("pwsh")).parent
        os.environ.pop("A0LITE_WINDOWS_SHELL", None)
        os.environ.pop("A0LITE_GIT_BASH_EXE", None)
        os.environ.update(A0LITE_HOME=home, ProgramFiles=home, ProgramW6432=home,
                          LOCALAPPDATA=home, PATH=os.pathsep.join(map(str, (fake, pwsh))))
        asyncio.run(check())
    print("PASS no Git installation, PowerShell schema and pre-warmed PowerShell 7")

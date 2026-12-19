"""Check setup without opening a browser or installing software."""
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
    from core import commands, paths
    from extensions import input as box, session
    from plugins.gdragon.windows.extensions import onboarding as o, _gitbash
    from unittest.mock import AsyncMock, Mock

    exe = Path(home) / "winget.exe"
    marker = paths.HOME / "windows-skip-git-setup"
    assert commands.find("winsetup")
    with (patch.object(box, "run", new_callable=AsyncMock) as menu,
          patch.object(o, "winget", return_value=exe) as alias,
          patch.object(o.subprocess, "run") as run,
          patch.object(os, "startfile") as browser,
          patch.object(box, "on_terminal", return_value=True)):
        token = session.captured.set([])
        try:
            await commands.run("/winsetup")
        finally:
            session.captured.reset(token)
        with patch.object(box, "on_terminal", return_value=False):
            await o.welcome(None)
        os.environ["A0LITE_WINDOWS_SHELL"] = "pwsh"
        await o.welcome(None)
        del os.environ["A0LITE_WINDOWS_SHELL"]
        menu.assert_not_awaited()
        menu.return_value = None
        await o.welcome(None)
        assert menu.call_args.args[0].choices[0][0] == "continue"
        menu.return_value = "skip"
        await o.welcome(None)
        assert marker.exists()
        menu.reset_mock()
        await o.welcome(None)
        menu.assert_not_awaited()
        alias.return_value = None
        menu.return_value = "download"
        await commands.run("/winsetup")
        assert "install" not in dict(menu.call_args.args[0].choices)
        browser.assert_called_once_with(o.DOWNLOAD)
        alias.return_value = exe
        menu.side_effect = ["install", "cancel"]
        await commands.run("/winsetup")
        run.assert_not_called()
        menu.side_effect = ["install", "yes"] * 3
        run.side_effect = [OSError(), Mock(returncode=1), Mock(returncode=0)]
        with patch.object(_gitbash, "discover", return_value=exe) as verify:
            for _ in range(3):
                await commands.run("/winsetup")
            verify.assert_called_once()
        assert run.call_args.args[0] == [str(exe), "install", "--id", "Git.Git", "-e", "--source", "winget"]
        assert run.call_count == 3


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
    print("PASS interactive setup, skip, remote suppression, consent, download and installer outcomes")

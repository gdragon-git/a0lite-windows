"""Local, optional Git for Windows setup. No installer runs during discovery."""
import asyncio
import os
from pathlib import Path
import subprocess

from core import config, paths, ui
from core.commands import command
from core.extensions import before

DOWNLOAD = "https://git-scm.com/install/windows"
ARGS = ("install", "--id", "Git.Git", "-e", "--source", "winget")


def winget():
    # Use the user's App Installer alias, never a project executable or .env PATH.
    base = Path(config.started.get("LOCALAPPDATA", ""))
    exe = base / "Microsoft/WindowsApps/winget.exe"
    return exe if exe.is_absolute() and exe.exists() else None


def open_page():
    ui.write(f"Download Git for Windows at {DOWNLOAD} and restart A0lite after installation.")
    try:
        os.startfile(DOWNLOAD)
    except OSError:
        ui.write("Could not open your browser. Use the link above.")


async def setup(manual=False):
    from extensions import input as box
    from ._gitbash import discover, executable
    from ._shell import child_env

    if not box.asking():
        if manual:
            ui.write(f"Run /winsetup in a local terminal. Git for Windows: {DOWNLOAD}")
        return
    marker = paths.HOME / "windows-skip-git-setup"
    if not manual:
        if os.environ.get("A0LITE_WINDOWS_SHELL", "").strip().lower() == "pwsh" or marker.exists():
            return
    if executable():
        if manual:
            ui.write("Git Bash detected. Use /wincheck to see the active shell.")
        return
    if os.environ.get("A0LITE_GIT_BASH_EXE"):
        ui.write("Check A0LITE_GIT_BASH_EXE or unset it to restore automatic Git Bash detection.")
        return
    exe = winget()
    choices = [("continue", "Continue with PowerShell 7")]
    if exe:
        choices.append(("install", "Install Git for Windows using WinGet"))
    else:
        ui.write("WinGet unavailable. You can download Git for Windows instead.")
    choices.extend([("download", "Open the official Git for Windows page"),
                    ("skip", "Continue and don't ask again in this A0lite home")])
    ui.write(f"Git Bash was not detected. Recommended for Bash command compatibility. {DOWNLOAD}")
    choice = await box.run(box.Box(label="Windows terminal setup", choices=choices))
    if choice == "skip":
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch(exist_ok=False)
        except FileExistsError:
            pass
        except OSError:
            ui.write("Could not save your preference. Continuing with PowerShell.")
    elif choice == "download":
        open_page()
    elif choice == "install" and exe:
        ui.write("winget " + " ".join(ARGS))
        confirm = box.Box(label="Install Git for Windows on this PC?",
                          choices=[("cancel", "Keep PowerShell"), ("yes", "Run WinGet")])
        if await box.run(confirm) != "yes":
            return
        try:
            result = await asyncio.to_thread(subprocess.run, [str(exe), *ARGS],
                                             cwd=exe.parent, env=child_env(config.started))
        except OSError:
            ui.write(f"WinGet could not start. Continuing with PowerShell. {DOWNLOAD}")
            return
        if result.returncode:
            ui.write(f"WinGet exited with code {result.returncode}. Continuing with PowerShell. {DOWNLOAD}")
        elif discover():
            ui.write("Git Bash detected. Restart A0lite to use it and remove any pwsh override.")
        else:
            ui.write("Git Bash could not be verified. Restart and check /wincheck or set A0LITE_GIT_BASH_EXE.")


if os.name == "nt":
    @before("core.kernel.session")
    async def welcome(call):
        await setup()

    @command("winsetup", "Check Git Bash or open interactive Windows terminal setup")
    async def winsetup(args: str):
        if args:
            raise ValueError("Use /winsetup without arguments.")
        await setup(manual=True)

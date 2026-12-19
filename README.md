# Native Windows for A0 Lite

[![A0 Lite Plugin](https://api.agent-zero.ai/lite/plugins/badge.svg?repo=gdragon-git/a0lite-windows)](https://www.agent-zero.ai/p/lite/plugins/?repo=gdragon-git/a0lite-windows)

Run [A0 Lite](https://github.com/agent0ai/a0lite) on Windows with a persistent Git Bash or PowerShell 7 terminal. The plugin adds keyboard input, Windows file locking and authenticated local sessions. No WSL or Docker is required.

**v0.2.6 supports A0 Lite 0.16.x.** Tested on Windows with Python 3.13 and A0 Lite 0.16.0. Earlier versions are unsupported. Use a standard user account and a trusted working directory. Read [SECURITY.md](SECURITY.md) before installing.

## Install

Start in a fresh PowerShell window. These commands create a separate home and virtual environment. Save the printed directory if you want to reuse it.

~~~powershell
$root = Join-Path $env:LOCALAPPDATA ("a0lite-" + [guid]::NewGuid())
Write-Output $root
$env:A0LITE_HOME = Join-Path $root 'home'
py -3.13 -m venv "$root\venv"
$env:PATH = "$root\venv\Scripts;" + $env:PATH
Set-Location $root
python -m pip install 'a0lite==0.16.0'
python -m a0lite plugins check gdragon-git/a0lite-windows
python -m a0lite plugins install gdragon-git/a0lite-windows
python -m a0lite wincheck
python -m a0lite
~~~

With A0 Lite 0.16.x already installed, use `a0lite plugins install gdragon-git/a0lite-windows` and restart. The runtime ID is `gdragon/windows`. Use a clean home if you previously copied a preview into that folder.

## Choose a terminal

- Git for Windows Bash is preferred. Git Bash uses UTF-8, preserves literal slash arguments and offers a python3 fallback when the command is absent or points to WindowsApps. Use relative paths for native programs.
- PowerShell 7 is the fallback. Set `$env:A0LITE_WINDOWS_SHELL='pwsh'` before launch to select it explicitly. Remove that variable and restart for automatic selection.
- For custom installations, set `A0LITE_GIT_BASH_EXE` to the absolute path of Git's usr/bin/bash.exe or `A0LITE_PWSH_EXE` to an absolute pwsh.exe path outside your working tree.
- Run `/wincheck` to see the selection. When Git Bash is missing, local interactive sessions offer setup. Run `/winsetup` to revisit it. Choose the official download page, confirm WinGet installation, continue with PowerShell or suppress future prompts for this home. Restart after installation.

The plugin starts a spare shell during a model turn when no terminal session exists. Unused spares close at the end of the turn. Reset and Ctrl+C terminate the shell job and its descendants. Full-screen programs may require a separate console.

## Maintenance

Run `a0lite plugins update gdragon/windows` to update. Use `a0lite plugins off gdragon/windows` to disable or `a0lite plugins remove gdragon/windows` to uninstall while the plugin is active. Restart after changes. Without this plugin, native Windows operations that rely on Unix interfaces may fail. To recover, close A0 Lite and return to a fresh home. Keep existing homes until your files are backed up. Uninstalling leaves Git for Windows and the home in place.

For development, clone the repository and run `python -I -B -X utf8 verify.py` from its root with A0 Lite 0.16.0, Git for Windows and PowerShell 7 installed. Tests use temporary homes. Installer and browser actions are mocked.

## License

[MIT](LICENSE). The terminal follow adapter includes code from A0 Lite under its [upstream MIT notice](LICENSE-A0LITE.txt).

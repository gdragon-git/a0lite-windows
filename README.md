# Native Windows for A0 Lite

[![A0 Lite Plugin](https://api.agent-zero.ai/lite/plugins/badge.svg?repo=gdragon-git/a0lite-windows)](https://www.agent-zero.ai/p/lite/plugins/?repo=gdragon-git/a0lite-windows)

Run [A0 Lite](https://github.com/agent0ai/a0lite) directly on Windows using your existing project folders, Python environments and Windows command-line tools. No WSL distribution or Docker installation is required.

Choose native Windows when your workflow depends on Windows programs or PowerShell cmdlets. Git Bash gives the agent familiar Bash commands alongside Windows executables. PowerShell 7 lets it work with Windows services and other system tools. Both shells keep their working directory and variables between calls. If your project needs Linux system calls or Linux-only binaries, choose WSL.

The plugin handles keystrokes in A0 Lite's console, coordinates settings writes between processes sharing an A0 Lite home, and authenticates local connections to running sessions. See [Security](SECURITY.md) for the trust boundary.

**v0.2.6 targets A0 Lite 0.16.x.** Verified on Windows with Python 3.13 and A0 Lite 0.16.0. Earlier A0 Lite versions are unsupported.

## Install

### Prerequisites

- Use a standard Windows account and a trusted working directory. Read [SECURITY.md](SECURITY.md) before installing.
- For the commands below, install Python 3.13 with the Python launcher and confirm that `py -3.13 --version` works.
- To run terminal commands, install [Git for Windows](https://git-scm.com/install/windows) or PowerShell 7. Windows PowerShell 5.1 cannot serve as the fallback. If Git Bash is missing, A0 Lite can offer to help install it.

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
- If Git Bash is unavailable, the plugin selects PowerShell 7. Make sure `pwsh.exe` is in the standard installation folder or on PATH, or specify its path below. To select PowerShell explicitly, set `$env:A0LITE_WINDOWS_SHELL='pwsh'` before launch. Remove the variable and restart to restore automatic selection.
- For custom installations, set `A0LITE_GIT_BASH_EXE` to Git's `usr/bin/bash.exe` or `A0LITE_PWSH_EXE` to `pwsh.exe`. Use absolute paths. Both executables must resolve outside the current directory and its subdirectories.
- Run `/wincheck` to see the selected backend. Selection alone does not verify that the executable starts.

### Git Bash setup

When Git Bash is missing, local interactive sessions offer setup unless you selected PowerShell explicitly or chose to suppress prompts for this home. Run `/winsetup` to revisit setup. If a custom Git Bash path is invalid, correct or remove the override first.

You can open the official download page, continue with PowerShell 7 or suppress future prompts. If the WinGet alias is available, you can also confirm installation through WinGet. Restart A0 Lite after installation and remove any PowerShell override to use Git Bash.

### Shell lifetime

When no terminal session exists, the plugin starts a spare shell during a model turn. Unused spares close at the end of the turn. Resetting the terminal or sending Ctrl+C to a running shell ends its Windows job, including child processes. At the A0 Lite input prompt, Ctrl+C can clear a draft or exit the session. Full-screen programs may require a separate console.

## Windows and WSL2 comparison

On one machine running A0 Lite 0.16.0 and Native Windows v0.2.6, **the three backends passed all 495 checks combined using a cloud model router**. Git Bash had the lowest median time and estimated cost of the two Windows options. WSL had the lowest overall median and cost.

| Backend | Perfect sessions | Median | Mean | Total tokens | Failed calls | Est. cost |
|---|---:|---:|---:|---:|---:|---:|
| Git Bash | 45/45 | 12.36 s | 15.21 s | 550,525 | 5/193 | $0.08109 |
| PowerShell 7 | 45/45 | 14.62 s | 15.90 s | 585,987 | 6/194 | $0.08899 |
| WSL Bash | 45/45 | 11.69 s | 15.15 s | 496,161 | 1/171 | $0.07327 |

Each backend ran 15 sessions per model with Claude Haiku 5.5, GPT-6 Luna and DeepSeek V4.1 Flash 1214. Times include agent startup and inference, excluding WSL distribution startup. Estimated costs cover all 45 sessions per row. All cloud sessions passed every graded task, including sessions with failed terminal calls.

In a separate ten-command replay without inference, Git Bash took **106.8 ms** at the median versus **564.3 ms** for WSL, an 81.1% reduction. WSL delivered warm output fastest. These tests measure different parts of the workflow.

The 45 additional local MiniCPM-V 4.7 sessions passed 143 of 165 checks. All 15 interval merge attempts missed the grading criteria.

[Read the 180-session report and charts](benchmarks/v0.2.6/README.md) · [Review the protocol](benchmarks/v0.2.6/PROTOCOL.md) · [Inspect session results](benchmarks/v0.2.6/agent-rounds.csv)

## Maintenance

Use these commands while the plugin is active. Restart A0 Lite after a change.

| Action | Command |
|---|---|
| Update a plugin installed from GitHub | `a0lite plugins update gdragon/windows` |
| Disable | `a0lite plugins off gdragon/windows` |
| Uninstall | `a0lite plugins remove gdragon/windows` |

Without the plugin, some A0 Lite operations depend on Unix interfaces that are unavailable on native Windows. If you cannot start or re-enable the plugin, close A0 Lite, open a fresh PowerShell window and repeat the [installation steps](#install) to create a new home **and reinstall the plugin**. Confirm the selection with `python -m a0lite wincheck`. Uninstalling leaves Git for Windows and the old home in place. Keep the old home until you have backed up your files.

For development, clone the repository and run `python -I -B -X utf8 verify.py` from its root with A0 Lite 0.16.0, Git for Windows and PowerShell 7 installed. Tests use temporary homes. Installer and browser actions are mocked.

## License

[MIT](LICENSE). The terminal follow adapter includes code from A0 Lite under its [upstream MIT notice](LICENSE-A0LITE.txt).

## Support development

This plugin is free and open source. If it makes your Windows workflow a little easier, you can [buy me a coffee](https://buymeacoffee.com/gdragon).

"""Exercise launch policy and reject incompatible interfaces without executing fixtures."""
import contextlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import a0lite

sys.path.insert(0, next(iter(a0lite.__path__)))
kit = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ), contextlib.chdir(tmp):
    root = Path(tmp)
    os.environ.update(A0LITE_HOME=tmp, A0LITE_WINDOWS_SHELL="pwsh")
    profile = root / "config/.a0lite"
    target = profile / "plugins/gdragon/windows"
    target.mkdir(parents=True)
    shutil.copy2(kit / "plugin.json", target)
    shutil.copytree(kit / "extensions", target / "extensions")
    (profile / "config.json").write_text('{"update":"off"}')
    from core import extensions, config
    extensions.load([])
    from plugins.gdragon.windows.extensions import windows, _shell, _gitbash
    from extensions import terminal, session

    windows.check_interfaces()
    for module, attr in [(terminal, "follow"), (session, "answer"),
                         (sys.modules["plugins.a0lite.acp.extensions.acp"], "lines")]:
        with patch.object(module, attr, None):
            try:
                windows.check_interfaces()
            except RuntimeError as exc:
                assert attr in str(exc)
            else:
                raise AssertionError(attr)
    assert Path(_shell.powershell()).is_absolute()
    for name in ["pwsh.exe", "Git/usr/bin/bash.exe", "Git/usr/bin/msys-2.0.dll", "Git/cmd/git.exe"]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    os.environ.update(A0LITE_PWSH_EXE=str(root / "pwsh.exe"),
                      A0LITE_GIT_BASH_EXE=str(root / "Git/usr/bin/bash.exe"))
    assert _gitbash.discover() is None
    try:
        _shell.powershell()
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("working directory candidate accepted")
    providers = {"sample": {"key": "$MiXeD"}, "second": {}, "literal": {"key": "literal"}}
    with patch.object(config, "load", return_value={"providers": providers}):
        original = dict(MIXED="test", SECOND_API_KEY="test", VISION_API_KEY="dev", GITHUB_TOKEN="dev")
        assert _shell.child_env(original) == dict(VISION_API_KEY="dev", GITHUB_TOKEN="dev")
        assert len(original) == 4
print("PASS executable paths, provider environment and all three interface checks")

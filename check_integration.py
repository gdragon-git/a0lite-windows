import asyncio, os, shutil, sys, tempfile
from pathlib import Path
import a0lite
kit = Path(__file__).resolve().parent
sys.path.insert(0,str(next(iter(a0lite.__path__))))
async def check():
    from core import extensions
    extensions.load([])
    from extensions import terminal
    shell = terminal.create_shell()
    print(type(shell).__module__)
    try:
        assert shell.exited() is None
        for command, expected in [("$global:a0n = 37; 5+7","12"),("$global:a0n + 11","48"),("cmd.exe /d /c exit 7","exit code 7"),("6*7","42"),("throw 'test'","exit code 1")]:
            result = await asyncio.wait_for(terminal.call(shell,command,"",False),10)
            print(str(result)[:150])
            assert expected in result.text and result.ok == (not expected.startswith("exit code"))
    finally:
        shell.close()
    assert type(shell.exited()) is int
if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["A0LITE_HOME"]=tmp
        target=Path(tmp)/"config/.a0lite/plugins/gdragon/windows"
        target.mkdir(parents=True)
        shutil.copy(kit/"plugin.json",target)
        shutil.copytree(kit/"extensions",target/"extensions",ignore=shutil.ignore_patterns("__pycache__"))
        import contextlib
        with contextlib.chdir(tmp): asyncio.run(check())
    print("PASS A0lite native shell integration")

"""Regression gates for PowerShell protocol and credentials. Run in a disposable Windows instance."""
import asyncio, sys, os, tempfile, shutil
from pathlib import Path
import a0lite

sys.path.insert(0, str(next(iter(a0lite.__path__))))
kit=Path(__file__).resolve().parent

async def test():
    from core import extensions
    extensions.load([])
    from extensions import terminal
    sh=terminal.create_shell()
    async def invoke(cmd, ok=True, contains=None):
        row=await asyncio.wait_for(terminal.call(sh,cmd,'',False),5)
        assert row.ok is ok, (cmd,row)
        if contains: assert contains in row.text, (cmd,row)
        assert '__A0END_' not in row.text
        return row.text
    try:
        await invoke("$b64='left'; $m='right'; $privateTest=38; function Test-Persist { $privateTest+4 }")
        assert (await invoke("Test-Persist")).strip()=="42"
        assert (await invoke("$b64+$m")).strip()=="leftright"
        await invoke("$global:repeats = 0; $b = 'valueB'; $sb = 'valueSB'")
        await invoke("$global:repeats++; 'ran-once'",contains="ran-once")
        msg=await invoke("if (",False)
        assert "ran-once" not in msg and msg.strip()!="[exit code 1]"
        assert (await invoke("$global:repeats")).strip()=="1"
        await invoke('$b + $sb',contains='valueBvalueSB')
        await invoke("throw 'test-error'",False,'test-error')
        await invoke("Get-Content -LiteralPath ./missing-file-123",False)
        await invoke("cmd.exe /d /c exit 7",False,"exit code 7")
        assert (await invoke("[Console]::Write('noLF')")).strip()=='noLF'
        assert (await invoke("6*7")).strip()=='42'
        await invoke("if ($env:CUSTOM_PROVIDER_KEY) {throw 'child environment'}; 'clean'",contains='clean')
        await invoke("@'\nabc\n'@ | Set-Content -Encoding utf8 sample.txt; Get-Content sample.txt",contains="abc")
        await invoke("Write-Output 'café ⚡'",contains='café ⚡')
        # Regression: StrictMode guard — $Error may be empty on first call
        await invoke("$Error.Clear(); Set-StrictMode -Version Latest; $ErrorActionPreference='Stop'")
        assert (await invoke("6*7")).strip()=='42'
        await invoke("throw 'strict-mode-recovery'",False,'strict-mode-recovery')
        await invoke("$Error.Clear()")
        assert (await invoke("return 'early-return'")).strip()=='early-return'
        assert (await invoke("6*7")).strip()=='42'
        await invoke("Set-StrictMode -Off; $ErrorActionPreference='Continue'")
        bg=await asyncio.wait_for(terminal.call(sh,'Start-Sleep -Seconds 10','',False,True),4)
        assert bg.ok is None and sh.busy
        await asyncio.wait_for(terminal.call(sh,'',chr(3),False,True),4)
        await asyncio.sleep(.15)
        assert sh.exited() is not None
    finally:
        sh.close()
        await sh.wait_closed()
    print('PASS StrictMode, replay, errors, status, no-LF, variable persistence, environment, multiline, Unicode and public cancellation')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        dst=Path(tmp)/'config/.a0lite/plugins/gdragon/windows'
        dst.mkdir(parents=True)
        shutil.copy(kit/'plugin.json',dst)
        shutil.copytree(kit/'extensions',dst/'extensions',ignore=shutil.ignore_patterns('__pycache__'))
        os.environ.update(A0LITE_HOME=tmp,CUSTOM_PROVIDER_KEY='synthetic-only')
        (dst.parents[2]/"config.json").write_text('{"providers":{"example":{"url":"https://example.invalid","key":"$custom_provider_key"}}}')
        wd=os.getcwd()
        try:
            os.chdir(tmp)
            asyncio.run(test())
        finally: os.chdir(wd)

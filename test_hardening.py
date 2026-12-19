"""Focused Windows regression tests. No model or existing user home needed."""
import asyncio, json, os, runpy, socket, sys, tempfile, time, types
from pathlib import Path
from unittest.mock import patch
here=Path(__file__).resolve().parent
def load(name):
    return runpy.run_path(str(here/'extensions'/('_'+name+'.py')))
async def main(root):
    sys.modules['core']=types.SimpleNamespace(paths=types.SimpleNamespace(HOME=root))
    lock=load('locking')
    with patch('msvcrt.locking',side_effect=[OSError('busy'),None,None]) as fake,patch('time.monotonic',side_effect=[0,31]):
        with lock['windows_lock'](root):
            assert fake.call_count==2
    sessions=load('sessions')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen()
        p=sessions['file_path']('demo')
        p.write_text(json.dumps(dict(host='127.0.0.1',port=s.getsockname()[1],pid=0)))
        assert not sessions['probe'](p)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        keys=list(pool.map(lambda _:sessions['_load_or_create_secret'](),range(24)))
    assert len(set(keys))==1
    shell=load('shell')['Shell']
    for cancel in (False,True):
        sh=shell()
        try:
            for cmd,status in [("return Get-Content ./no-file-here","1"),("Write-Error 'probe'; return","1"),("cmd.exe /d /c exit 7; Write-Output 'ok'","0"),("return 'ok'","0"),("6*7","0")]:
                sh.run(cmd)
                assert await sh.wait_idle(4) and sh.status==status,(cmd,sh.status)
            out=root/('done'+str(cancel))
            ready=root/('ready'+str(cancel))
            cmd=f"from pathlib import Path;import time;Path(r'{ready}').touch();time.sleep(1);Path(r'{out}').touch()"
            sh.run(f"""& '{sys.executable}' -I -B -c "{cmd}" """)
            t=time.monotonic()
            while not ready.exists() and time.monotonic()-t<5: await asyncio.sleep(.02)
            assert ready.exists()
            proc=sh._proc
            t=time.monotonic()
            if cancel: sh.send('\x03\n')
            else: sh.close()
            assert time.monotonic()-t<.25
            await sh.wait_closed()
            assert proc.poll() is not None
            await asyncio.sleep(1.2)
            assert not out.exists(), 'child survived'
        finally: sh.close()
    print('PASS child cancellation and close, early return, compound status, lock retry, key publication and stale listener')
with tempfile.TemporaryDirectory() as temp:
    wd=os.getcwd()
    try:
        os.chdir(temp)
        asyncio.run(main(Path(temp)))
    finally:os.chdir(wd)

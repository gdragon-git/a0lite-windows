"""Real Windows concurrent terminal regression test through the installed hook."""
import asyncio, tempfile, os, shutil, sys, time
from pathlib import Path
import a0lite
sys.path.insert(0,str(next(iter(a0lite.__path__))))
kit=Path(__file__).resolve().parent

async def run():
    from core import extensions
    extensions.load([])
    from extensions import terminal
    x,y=terminal.create_shell(),terminal.create_shell()
    async def one(sh,cmd):
        r=await asyncio.wait_for(terminal.call(sh,cmd,"",False),7)
        assert r.ok and "__A0END_" not in r.text, r.text[:120]
        return r.text
    try:
        await asyncio.gather(one(x,"'ready'"),one(y,"'ready'"))
        counter=[0]
        old=x.wait_activity
        async def tracked(*a,**kw):
            counter[0]+=1
            return await old(*a,**kw)
        x.wait_activity=tracked
        slow=asyncio.create_task(one(x,"Start-Sleep -Milliseconds 800; 'slow-token'"))
        await asyncio.sleep(.05)
        for i in range(5):
            v=await one(y,"[Console]::Write('quick-%d')"%i)
            assert v.strip()==f'quick-{i}',v[:80]
        assert not slow.done(), "fast shell waited on slow shell"
        assert (await slow).strip()=="slow-token"
        assert 0 < counter[0] < 100, counter
        big=await one(y,"[Console]::Write(('é' * 131072))")
        assert big=='é'*131072, (len(big),big[-20:])
        v=await one(x,"[Console]::WriteLine(('Q'*1500000))")
        assert len(v)<1100000 and 'truncat' in v.lower() and v.endswith('Q')
        assert (await one(x,'11*9')).strip()=='99'
        assert (await one(x,"'recovered'")).strip()=='recovered'
    finally:
        x.close()
        y.close()
        await asyncio.gather(x.wait_closed(),y.wait_closed())
    print("PASS activity path, independent shells, bounded capture, UTF-8 framing and recovery")

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        dst=Path(tmp)/'config/.a0lite/plugins/gdragon/windows'
        dst.mkdir(parents=True)
        shutil.copy(kit/'plugin.json',dst)
        shutil.copytree(kit/'extensions',dst/'extensions',ignore=shutil.ignore_patterns('__pycache__'))
        os.environ.update(A0LITE_HOME=tmp)
        wd=os.getcwd()
        try:
            os.chdir(tmp)
            asyncio.run(run())
        finally:os.chdir(wd)

"""Pre-warm only the native Windows plugin's selected shell."""
import os

if os.name == "nt":
    from .windows import check_interfaces
    check_interfaces()
    import asyncio, time
    from core.extensions import wrap,before
    from extensions import terminal
    metrics={}
    spare=None
    task=None
    directory=None

    async def prime():
        global spare,directory
        start=time.perf_counter()
        s=None
        try:
            directory=os.getcwd()
            s=terminal.create_shell()
            s.run(getattr(s, 'warm_command', '$null = 1'))
            if await s.wait_idle(6) and s.status=='0' and s.exited() is None:
                s.text=s.pending=s.command=''
                metrics['ready_ms']=round((time.perf_counter()-start)*1000,3)
                spare,s=s,None
        except Exception:
            metrics['warm_error']=True
        finally:
            if s is not None:s.close()

    @wrap("extensions.terminal.create_shell",order=-500)
    def acquire(call,proceed):
        global spare
        if spare is not None:
            s,spare=spare,None
            if directory==os.getcwd() and s.exited() is None:
                metrics['claimed']=True
                return s
            s.close()
        return proceed()

    @before("extensions.chat.end")
    def cleanup(call=None):
        global spare
        if task is not None and not task.done():task.cancel()
        if spare is not None:
            spare.close()
            spare=None

    @wrap("extensions.agent.turn")
    async def overlap(call,proceed):
        global task
        if terminal.shells or task is not None:return await proceed()
        metrics.clear()
        metrics['claimed']=False
        task=asyncio.create_task(prime())
        try:return await proceed()
        finally:
            cleanup()
            pending,task=task,None
            await asyncio.gather(pending,return_exceptions=True)

"""Async facade for the two ACP stdin operations in A0lite 0.16.x."""
import asyncio
import sys


class Pipe:
    async def readline(self):
        from extensions import session
        data = await asyncio.to_thread(sys.stdin.buffer.readline, session.LIMIT + 1)
        if len(data) > session.LIMIT:
            raise ValueError("ACP frame too large")
        return data

    async def read(self):
        # Worker waits for the parent to close its pipe. Discard in bounded chunks.
        while await asyncio.to_thread(sys.stdin.buffer.read1, 65536):
            pass
        return b""


async def lines():
    return Pipe()

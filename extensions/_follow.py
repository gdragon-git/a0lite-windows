# Copyright Agent Zero s.r.o. 2026
# MIT License, see LICENSE-A0LITE.txt

import asyncio
import time

import extensions.terminal as t


def install():
    """Install the follow adapter into extensions.terminal, replacing t.follow."""
    if getattr(t.follow, "_a0lite_adapter", False):
        return

    original_follow = t.follow

    async def follow(shell: t.Shell, mode: str, wait=None) -> t.Result:
        """Collect output until the command ends or it is time to hand control back; the text for the model.

        It went well with exit code 0, badly with another or when the shell is gone, and goes on otherwise.
        """
        if not hasattr(shell, "wait_activity"):
            return await original_follow(shell, mode, wait)

        first, between, total, dialog = t.TIMES[mode]
        if wait is not None:
            first = between = total = wait
        start = last = time.monotonic()
        got = False
        while True:
            now = time.monotonic()
            if shell.absorb():
                last, got = now, True
            tail = t.clean(shell.pending)
            asks = t.DIALOG.search(tail.strip() or shell.text.strip().rpartition("\n")[2])
            if not shell.busy:
                note = "" if shell.status == "0" else f"[exit code {shell.status}]"
            elif (code := shell.exited()) is not None:
                note = f"[The shell exited with code {code}. The next command starts a new one.]"
            elif now - start > total:
                note = f"[Still running after {total}s. {t.TIMEOUT_HINT}]"
            elif not got and now - start > first:
                note = f"[No output for {first}s. {t.TIMEOUT_HINT}]"
            elif got and now - last > between:
                note = f"[No new output for {between}s. {t.TIMEOUT_HINT}]"
            elif got and now - last > dialog and asks:
                note = "[It seems to wait for an answer. Type one with `input` alone, \"\\n\" for Enter, or call without arguments to wait if it does not.]"
            else:
                deadline = min(start + total, last + between if got else start + first)
                if got and asks:
                    deadline = min(deadline, last + dialog)
                await shell.wait_activity(max(0.001, min(0.25, deadline - now)))
                continue
            result, shell.text, shell.pending = (shell.text + tail).strip("\n"), "", ""
            if hasattr(shell, "_tail"):
                shell._tail = b""  # partial output was delivered with this result
            ok = shell.status == "0" if not shell.busy else False if shell.exited() is not None else None
            return t.Result(f"{result}\n{note}".strip() or "[no output]", ok)

    follow._a0lite_adapter = True
    t.follow = follow

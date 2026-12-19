"""Check the default Windows Git Bash backend offline in a disposable home."""
import asyncio
import os
from pathlib import Path
import shutil
import sys
import tempfile
import a0lite

sys.path.insert(0, next(iter(a0lite.__path__)))
kit = Path(__file__).resolve().parent


async def test():
    from core import extensions, paths
    extensions.load([])
    from extensions import agent, tools, terminal
    assert "Git Bash on Windows" in agent.sections()["cwd"]
    from plugins.gdragon.windows.extensions import prewarm
    description = next(s["function"]["description"] for s in tools.schemas()
                       if s["function"]["name"] == "terminal")
    assert description == (paths.ROOT / "prompts/terminal.md").read_text(encoding="utf8").strip()
    spare = None

    async def no_tool():
        nonlocal spare
        await asyncio.sleep(1)
        spare = prewarm.spare
        assert spare is not None

    await prewarm.overlap(None, no_tool)
    await spare.wait_closed()
    assert spare.exited() is not None and prewarm.spare is None

    async def turn():
        await asyncio.sleep(1)
        s = terminal.create_shell()
        assert prewarm.metrics['claimed']
        try:
            for command, expected, ok in [
                ('test -z "$DEMO_SECRET" && test "$GITHUB_TOKEN" = synthetic-dev && echo filtered', 'filtered', True),
                ('echo "$MSYSTEM"; x=41; mkdir "a b"; cd "a b"', 'MINGW64', True),
                ('echo $((x+1))', '42', True),
                ('pwd', '/a b', True),
                ("printf %s \"a'b\"", "a'b", True),
                ("printf 'héllo 世界\\n'", 'héllo 世界', True),
                ("cat <<'EOF'\nline one\nline two\nEOF", 'line one\nline two', True),
                ("python3 - <<'PY'\nprint(6*7)\nPY", '42', True),
                ("python3 -c 'import sys; print(sys.flags.utf8_mode, sys.stdout.encoding, \"東京\")'",
                 "1 utf-8 東京", True),
                ("python3 -c 'import sys; print(sys.argv[1])' /literal", "/literal", True),
                ("python3 -c 'import pathlib; print(pathlib.Path(\".\").is_dir())'", "True", True),
                ("printf 'bad' >&2; false", 'bad', False),
                ("echo recovered", 'recovered', True),
                ("echo __A0END_fakemarker__0", "__A0END_fakemarker__0", True),
            ]:
                r = await asyncio.wait_for(terminal.call(s, command, "", False), 8)
                assert r.ok == ok and expected in r.text, (command, r)
            s.run("read -r line; echo input-$line")
            await asyncio.sleep(.1)
            s.send("answer\n")
            assert await s.wait_idle(3) and "input-answer" in s.text
            s.run("printf '%*s\\n' 262144 '' | tr ' ' x")
            assert await s.wait_idle(8) and s.text.rstrip("\n") == "x"*262144
            s.run("sleep 30")
            await asyncio.sleep(.1)
            s.send("\x03")
            await s.wait_closed()
            assert s.exited() is not None
        finally:
            s.close()
            await s.wait_closed()

    await prewarm.overlap(None, turn)
    s = terminal.create_shell()
    try:
        result = await asyncio.wait_for(terminal.call(s, 'echo "$'+'{x-unset}"', "", False), 6)
        assert result.ok and "unset" in result.text
    finally:
        s.close()
        await s.wait_closed()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="gitbash check ") as root:
        old = Path.cwd()
        profile = Path(root) / "config/.a0lite"
        plugin = profile / "plugins/gdragon/windows"
        plugin.mkdir(parents=True)
        shutil.copy2(kit / "plugin.json", plugin)
        shutil.copytree(kit / "extensions", plugin / "extensions", ignore=shutil.ignore_patterns("__pycache__"))
        (profile / "config.json").write_text('{"update":"off","providers":{"demo":{"url":"https://example.invalid","key":"$DEMO_SECRET"}}}')
        os.environ.update(A0LITE_HOME=root, DEMO_SECRET="synthetic", GITHUB_TOKEN="synthetic-dev")
        os.environ.pop("A0LITE_WINDOWS_SHELL", None)
        try:
            os.chdir(root)
            asyncio.run(test())
        finally:
            os.chdir(old)
    print("PASS Git Bash schema, warm-up, state, input, output, cancellation and cleanup")

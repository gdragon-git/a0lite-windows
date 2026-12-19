"""
test_schema.py — Tests for the Windows terminal schema replacement.

Run with:
    python -I -B -X utf8 test_schema.py
"""

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

kit = Path(__file__).resolve().parent
sys.path.insert(0, str(next(iter(__import__("a0lite").__path__))))


async def check():
    from core import extensions
    extensions.load([])
    from extensions import terminal, tools

    # Get the schemas
    schemas = tools.schemas()

    # Find the terminal schema
    terminal_schema = next((s for s in schemas if s["function"]["name"] == "terminal"), None)
    assert terminal_schema is not None, "terminal tool not found in schemas"

    description = terminal_schema["function"]["description"]

    # Should have Windows-specific description, not stock bash description
    assert "PowerShell" in description, f"Expected PowerShell in description, got: {description[:100]}"
    assert "Set-Content" in description, f"Expected Set-Content in description"
    assert "Get-Content" in description and "Batch" in description
    assert "nohup" not in description, f"Expected nohup removed from description"
    assert "bash" not in description, f"Expected bash removed from description"

    # Parameters should be preserved
    params = terminal_schema["function"]["parameters"]
    assert "command" in params["properties"]
    assert "session" in params["properties"]
    assert "background" in params["properties"]
    assert params["properties"]["command"]["type"] == "string"
    assert params["properties"]["session"]["type"] == "integer"

    # Other tools should be unaffected
    other_tools = [s for s in schemas if s["function"]["name"] != "terminal"]
    for schema in other_tools:
        desc = schema["function"]["description"]
        # Other tools should not have PowerShell-specific text
        assert "Set-Content" not in desc, f"Other tool {schema['function']['name']} has PowerShell text"

    # Verify shell still works
    shell = terminal.create_shell()
    try:
        assert shell.exited() is None
        result = await asyncio.wait_for(terminal.call(shell, "6*7", "", False), 10)
        assert "42" in result.text
        assert result.ok is True
    finally:
        shell.close()
        await shell.wait_closed()

    print("PASS: test_schema — Windows terminal description loaded, other tools preserved")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["A0LITE_HOME"] = tmp
        target = Path(tmp) / "config/.a0lite/plugins/gdragon/windows"
        target.mkdir(parents=True)
        shutil.copy(kit / "plugin.json", target)
        shutil.copytree(
            kit / "extensions",
            target / "extensions",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        import contextlib
        with contextlib.chdir(tmp):
            asyncio.run(check())


if __name__ == "__main__":
    main()

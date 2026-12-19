"""Test that `python -m a0lite acp` responds to an initialize JSON-RPC request.

Runs the real ACP command as a subprocess with piped stdin/stdout, sends one
initialize message, and verifies the response contains protocolVersion.
Uses the Windows _acp.lines() replacement to avoid connect_read_pipe failures.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent



def run_test(tmp: str) -> None:
    """Run the ACP subprocess, send initialize, read response."""
    # Set up a minimal plugin environment with the ACP plugin and our _acp hook
    target = Path(tmp) / "config" / ".a0lite" / "plugins" / "gdragon" / "windows"
    target.mkdir(parents=True)
    shutil.copy(KIT / "plugin.json", target)
    shutil.copytree(KIT / "extensions", target / "extensions",
                    ignore=shutil.ignore_patterns("__pycache__"))
    env = os.environ.copy()
    env["A0LITE_HOME"] = tmp

    # The initialize request
    request = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {}
    }) + "\n"

    # Run `python -m a0lite acp` using __main__.py from the a0lite package
    proc = subprocess.Popen(
        [sys.executable, "-I", "-B", "-X", "utf8", "-m", "a0lite", "acp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=tmp,
    )

    try:
        stdout_data = proc.communicate(input=request.encode("utf-8"), timeout=15)
        output = stdout_data[0].decode("utf-8", errors="replace").strip()
        stderr_out = stdout_data[1].decode("utf-8", errors="replace")

        assert proc.returncode == 0, stderr_out
        if not output:
            raise AssertionError(f"No output from acp. stderr: {stderr_out[:500]}")

        # Parse the first line of output as JSON
        line = output.split("\n")[0]
        response = json.loads(line)

        assert response.get("id") == 1 and response.get("jsonrpc") == "2.0", response
        assert "protocolVersion" in response.get("result", {}), (
            f"No protocolVersion in response: {response}"
        )
        assert response["result"]["protocolVersion"] == 1, (
            f"Unexpected protocolVersion: {response['result']['protocolVersion']}"
        )
        print(f"protocolVersion = {response['result']['protocolVersion']}")
        print(f"agentInfo = {response['result'].get('agentInfo', {})}")

    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        run_test(tmp)
    print("PASS test_acp")


if __name__ == "__main__":
    main()

"""Run isolated Windows plugin checks with per-file time limits."""
from pathlib import Path
import os, subprocess, sys

root = Path(__file__).resolve().parent
if os.name != 'nt':
    sys.exit("Run on Windows with Python 3.12+ and A0lite 0.16.x installed.")
failures = []
for path in sorted([*root.glob("test_*.py"), *root.glob("check_*.py")]):
    try:
        result = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(path)],
                                # Legacy tests exercise PowerShell even on machines with Git.
                                env=dict(os.environ, A0LITE_WINDOWS_SHELL="pwsh"),
                                cwd=root, capture_output=True, timeout=75, encoding='utf8', errors='replace')
        log = (result.stdout + '\n' + result.stderr).strip()
        ok = (result.returncode == 0 and "PASS" in log and "Traceback (" not in log and "FAIL:" not in log and "failed to load:" not in log)
        print(path.name, log.splitlines()[-1][:125] if log else "no results", flush=True)
        if not ok:
            print(log[-900:])
            failures.append(path.name)
    except subprocess.TimeoutExpired:
        failures.append(path.name)
if failures:
    sys.exit("Failed: " + ", ".join(failures))
print("All checks passed.")

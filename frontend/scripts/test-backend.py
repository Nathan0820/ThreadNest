"""Run an isolated SQLite-backed API for browser tests; never touch development data.

`test-backend.py operator <username>` grants operator rights in that same test database.
"""
import contextlib
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
backend = ROOT / "backend"
local_python = backend / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
python = os.environ.get("BACKEND_PYTHON") or (str(local_python) if local_python.exists() else sys.executable)

if sys.argv[1:2] == ["operator"]:
    # playwright.config.ts shares BROWSER_TEST_DIR with the tests, so this finds the running API's database.
    database = "sqlite:///" + str(Path(os.environ["BROWSER_TEST_DIR"]) / "test.sqlite")
    sys.exit(subprocess.run([python, "-m", "scripts.set_operator", sys.argv[2]], cwd=backend,
                            env={**os.environ, "DATABASE_URL": database}).returncode)

shared = os.environ.get("BROWSER_TEST_DIR")
with contextlib.nullcontext(shared) if shared else tempfile.TemporaryDirectory(prefix="threadnest-browser-tests-") as directory:
    environment = {
        **os.environ,
        "DATABASE_URL": "sqlite:///" + str(Path(directory) / "test.sqlite"),
        "JWT_SECRET_KEY": secrets.token_hex(32),
    }
    subprocess.run([python, "-m", "alembic", "upgrade", "head"], cwd=backend, env=environment, check=True)
    process = subprocess.Popen([python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", os.environ.get("TEST_BACKEND_PORT", "8012")], cwd=backend, env=environment)
    def stop(_number, _frame):
        process.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        code = process.wait()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
    sys.exit(code)

"""Run an isolated SQLite-backed API for browser tests; never touch development data.

`test-backend.py operator <username>` grants operator rights in that same test database.
Emails go to a tiny local SMTP catcher that appends each message to mail.jsonl in that folder.
"""
import contextlib
import email
import email.policy
import json
import os
import socketserver
import threading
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

class MailCatcher(socketserver.StreamRequestHandler):
    """Just enough SMTP for smtplib.send_message; test-only, bound to 127.0.0.1."""

    def reply(self, line):
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        self.reply("220 threadnest-test")
        while line := self.rfile.readline():
            verb = line[:4].upper()
            if verb == b"DATA":
                self.reply("354 end with .")
                data = b""
                while (chunk := self.rfile.readline()) not in (b".\r\n", b""):
                    data += chunk[1:] if chunk.startswith(b"..") else chunk
                message = email.message_from_bytes(data, policy=email.policy.default)
                record = {"to": message["To"], "subject": message["Subject"],
                          "body": message.get_body().get_content()}
                with open(self.server.mailbox, "a") as mailbox:
                    mailbox.write(json.dumps(record) + "\n")
                self.reply("250 queued")
            elif verb == b"QUIT":
                return self.reply("221 bye")
            else:
                self.reply("250 ok")


shared = os.environ.get("BROWSER_TEST_DIR")
with contextlib.nullcontext(shared) if shared else tempfile.TemporaryDirectory(prefix="threadnest-browser-tests-") as directory:
    environment = {
        **os.environ,
        "DATABASE_URL": "sqlite:///" + str(Path(directory) / "test.sqlite"),
        "JWT_SECRET_KEY": secrets.token_hex(32),
        "MEDIA_DIR": str(Path(directory) / "media"),
    }
    catcher = socketserver.ThreadingTCPServer(("127.0.0.1", 0), MailCatcher)
    catcher.daemon_threads = True
    catcher.mailbox = str(Path(directory) / "mail.jsonl")
    threading.Thread(target=catcher.serve_forever, daemon=True).start()
    environment.update(SMTP_HOST="127.0.0.1", SMTP_PORT=str(catcher.server_address[1]),
                       APP_ORIGIN="http://127.0.0.1:3100")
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

"""Exercise Docker services in a disposable Compose project, then remove its data."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]


def main():
    project = "threadnest-smoke-" + uuid4().hex[:12]
    process_environment = os.environ.copy()
    for key in ("DOCKER_POSTGRES_PASSWORD", "DOCKER_JWT_SECRET_KEY", "DOCKER_API_PORT", "DOCKER_MAILPIT_PORT"):
        process_environment.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="threadnest-docker-test-") as directory:
        environment = Path(directory) / ".env"
        # Reserved URL characters are intentional: the password uses PGPASSWORD.
        environment.write_text(
            f"DOCKER_POSTGRES_PASSWORD='test@:/?#%&${secrets.token_hex(16)}'\n"
            f"DOCKER_JWT_SECRET_KEY={secrets.token_hex(32)}\n"
            "DOCKER_API_PORT=0\n"
            "DOCKER_MAILPIT_PORT=0\n"
        )
        environment.chmod(0o600)
        compose = ["docker", "compose", "--project-name", project, "--env-file", str(environment), "-f", str(ROOT / "compose.yaml")]

        def run(*arguments, check=True, override=None):
            command = compose + (["-f", str(override)] if override else []) + list(arguments)
            result = subprocess.run(command, cwd=ROOT, env=process_environment, capture_output=True, text=True)
            if check and result.returncode:
                raise RuntimeError(f"Compose failed ({arguments[0]}): {result.stderr[-2000:]}")
            return result

        def start():
            run("up", "--detach", "--wait", "--wait-timeout", "180", "--no-build")
            address = run("port", "backend", "8000").stdout.strip()
            return "http://" + address

        def request(base, method, path, body=None, token=None):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = "Bearer " + token
            data = json.dumps(body).encode() if body is not None else None
            try:
                response = urlopen(Request(base + path, data=data, headers=headers, method=method), timeout=10)
            except HTTPError as error:
                response = error
            with response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None

        try:
            print("Starting isolated Docker project:", project, flush=True)
            base = start()
            # /docs is HTML; use a direct request instead of the JSON helper.
            with urlopen(base + "/docs", timeout=10) as response:
                assert response.status == 200
            headers = []
            user_ids = []
            accounts = []
            for name in ("alice", "bobby"):
                credentials = {"email": f"{name}@example.com", "password": "long-smoke-test-password"}
                status, user = request(base, "POST", "/users", {"username": name, **credentials})
                assert status == 201, ("register", status)
                user_ids.append(user["id"])
                accounts.append(credentials)
                status, login = request(base, "POST", "/login", credentials)
                assert status == 200, ("login", status)
                headers.append(login["access_token"])
                assert request(base, "GET", "/users/me", token=headers[-1])[0] == 200
            payload = {"title": "Docker test", "content": "Persistence and ownership", "published": True}
            assert request(base, "POST", "/posts", payload)[0] == 401
            status, post = request(base, "POST", "/posts", payload, headers[0])
            assert status == 201 and post["data"]["author_id"] == user_ids[0]
            path = f"/posts/{post['data']['id']}"
            for endpoint in ("/posts", "/posts/latest", path):
                assert request(base, "GET", endpoint)[0] == 401
                assert request(base, "GET", endpoint, token=headers[1])[0] == 200
            assert request(base, "PUT", path, payload, headers[1])[0] == 403
            assert request(base, "DELETE", path, token=headers[1])[0] == 403
            status, draft = request(base, "POST", "/posts", {**payload, "published": False}, headers[0])
            assert status == 201
            draft_path = f"/posts/{draft['data']['id']}"
            assert request(base, "GET", draft_path, token=headers[1])[0] == 404
            assert request(base, "GET", draft_path, token=headers[0])[0] == 200
            run("exec", "-T", "backend", "python", "-c", "import os,pathlib,shutil; assert os.geteuid()!=0; assert not pathlib.Path('/app/.env').exists(); assert not pathlib.Path('/app/venv').exists(); assert shutil.which('gcc') is None; assert os.access('/media', os.W_OK)")
            revision = run("exec", "-T", "backend", "python", "-m", "alembic", "current").stdout
            assert "0013" in revision
            print("Container migrations, login, ownership, and non-root runtime passed.", flush=True)
            run("down")
            base = start()
            status, login = request(base, "POST", "/login", accounts[0])
            assert status == 200
            assert request(base, "GET", path, token=login["access_token"])[1] == post
            print("Accounts and posts persisted after removing and recreating containers.", flush=True)
            run("down")
            override = Path(directory) / "migration-failure.json"
            override.write_text(json.dumps({"services": {"migrate": {"command": ["python", "-c", "raise SystemExit(42)"]}}}))
            failure = run("up", "--detach", "--no-build", "backend", check=False, override=override)
            assert failure.returncode != 0, "A failed migration must fail startup"
            raw = run("ps", "--all", "--format", "json").stdout.strip()
            rows = json.loads(raw) if raw.startswith("[") else [json.loads(line) for line in raw.splitlines() if line]
            assert not any(row.get("Service") == "backend" and row.get("State") == "running" for row in rows)
            print("A failed migration correctly blocked API startup.", flush=True)
        except Exception:
            print("Unexpected smoke-test failure; recent service logs follow.", flush=True)
            diagnostics = run(
                "logs", "--no-color", "--tail", "60", "db", "migrate", "backend", check=False
            )
            print(diagnostics.stdout[-16000:], flush=True)
            if diagnostics.stderr:
                print(diagnostics.stderr[-2000:], flush=True)
            raise
        finally:
            run("down", "--volumes", "--remove-orphans")
            print("Removed only this smoke project's containers, network, and volume.", flush=True)


if __name__ == "__main__":
    main()

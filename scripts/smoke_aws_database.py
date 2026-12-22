#!/usr/bin/env python3
"""Exercise cloud database roles in disposable Docker containers, without AWS access."""
import argparse
import json
import os
import re
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

TEMPLATE = Path(__file__).resolve().parents[1] / "infra" / "aws" / "server.yaml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="threadnest-backend:aws-demo")
    args = parser.parse_args()
    name = "threadnest-aws-smoke-" + uuid4().hex[:10]
    network, database, api, restored = name, name + "-db", name + "-api", name + "-restored"
    master, migrator, password, jwt = (secrets.token_hex(32) for _ in range(4))

    def docker(*parts, environment=None, check=True):
        return subprocess.run(["docker", *parts], env={**os.environ, **(environment or {})}, capture_output=True, text=True, check=check)

    def run_job(user, command, secret, extra=None, host=database):
        environment = {"PGPASSWORD": secret, **(extra or {})}
        envargs = []
        for variable in environment:
            envargs += ["-e", variable]
        docker("run", "--rm", "--network", network, "--read-only", *envargs,
            "-e", "DB_HOST=" + host, "-e", "DB_USER=" + user, "-e", "DB_NAME=threadnest",
            args.image, "python", "-m", command, environment=environment)

    def start_database(container):
        docker("run", "-d", "--name", container, "--network", network,
            "-e", "POSTGRES_DB=threadnest", "-e", "POSTGRES_USER=threadnestadmin", "-e", "POSTGRES_PASSWORD",
            "--tmpfs", "/var/lib/postgresql", "postgres:18-bookworm", environment={"POSTGRES_PASSWORD": master})
        for _ in range(60):
            # Over TCP, because the image's first-run server listens only on its socket.
            if docker("exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "threadnestadmin", "-d", "threadnest", check=False).returncode == 0:
                return
            time.sleep(1)
        raise RuntimeError("Disposable PostgreSQL did not start")

    def query(container, statement):
        return docker("exec", container, "psql", "-U", "threadnestadmin", "-d", "threadnest", "-v", "ON_ERROR_STOP=1", "-Atc", statement).stdout.splitlines()

    def contents(container):
        """Every table's row count, owner and grants, and the owner of the schema."""
        tables = query(container, "SELECT relname FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace ORDER BY 1")
        return (
            {table: query(container, f'SELECT count(*) FROM public."{table}"') for table in tables},
            query(container, "SELECT relname, relkind, relowner::regrole, (SELECT array_agg(a::text ORDER BY a::text) FROM unnest(coalesce(relacl, acldefault(CASE relkind WHEN 'S' THEN 's' ELSE 'r' END::\"char\", relowner))) a) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'S') ORDER BY 1"),
            query(container, "SELECT nspowner::regrole, has_schema_privilege('threadnest_app', 'public', 'CREATE') FROM pg_namespace WHERE nspname = 'public'"),
        )

    def request(method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as response:
            return response.code, json.load(response)

    try:
        docker("network", "create", network)
        start_database(database)
        roles = {"MIGRATOR_PASSWORD": migrator, "APP_PASSWORD": password}
        run_job("threadnestadmin", "scripts.bootstrap_database", master, roles)
        run_job("threadnest_migrator", "scripts.migrate_database", migrator)
        print("Bootstrap and migrations passed with separate database roles", flush=True)
        docker("run", "-d", "--name", api, "--network", network, "--read-only", "-p", "127.0.0.1::8000",
            "-e", "DB_HOST=" + database, "-e", "DB_NAME=threadnest", "-e", "DB_USER=threadnest_app",
            "-e", "PGPASSWORD", "-e", "JWT_SECRET_KEY", args.image,
            environment={"PGPASSWORD": password, "JWT_SECRET_KEY": jwt})
        port = json.loads(docker("inspect", api).stdout)[0]["NetworkSettings"]["Ports"]["8000/tcp"][0]["HostPort"]
        base = "http://127.0.0.1:" + port
        for _ in range(60):
            try:
                if request("GET", "/health/ready")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("API did not become ready with its limited database role")
        credentials = {"username": "aws_smoke", "email": "aws-smoke@example.com", "password": secrets.token_hex(20)}
        assert request("POST", "/users", credentials)[0] == 201
        status, data = request("POST", "/login", {k: credentials[k] for k in ("email", "password")})
        assert status == 200
        token = data["access_token"]
        assert request("GET", "/users/me", token=token)[0] == 200
        status, post = request("POST", "/posts", {"title": "Cloud role test", "content": "works", "published": False}, token)[0:2]
        assert status == 201
        post_id = post["data"]["id"]
        assert request("GET", "/posts/" + str(post_id))[0] == 401
        # SQL role must prevent schema changes and writes to migration history.
        for statement in ("CREATE TABLE public.should_be_denied(id int)", "UPDATE public.alembic_version SET version_num = 'bad'"):
            result = docker("exec", "-e", "PGPASSWORD", database, "psql", "-h", "127.0.0.1", "-U", "threadnest_app", "-d", "threadnest", "-v", "ON_ERROR_STOP=1", "-c", statement, environment={"PGPASSWORD": password}, check=False)
            assert result.returncode != 0, "API role unexpectedly has DDL or migration-history access"
        # Restore as the runbook does: new logins first, then the dump made by the nightly job's own command.
        dump = re.search(r"pg_dump .*", TEMPLATE.read_text())[0].replace("/dump/", "/tmp/")
        docker("exec", "-e", "PGPASSWORD", "-e", "PGHOST=127.0.0.1", "-e", "PGUSER=threadnest_migrator", "-e", "PGDATABASE=threadnest",
            database, "sh", "-c", dump, environment={"PGPASSWORD": migrator})
        start_database(restored)
        run_job("threadnestadmin", "scripts.bootstrap_database", master, roles, host=restored)
        copy = subprocess.run(["docker", "exec", database, "cat", "/tmp/threadnest.dump"], capture_output=True, check=True).stdout
        subprocess.run(["docker", "exec", "-i", restored, "pg_restore", "--exit-on-error", "--single-transaction", "-U", "threadnestadmin", "-d", "threadnest"],
            input=copy, capture_output=True, check=True)
        before, after = contents(database), contents(restored)
        assert before == after, f"The restored database differs from the original: {[pair for pair in zip(before, after) if pair[0] != pair[1]]}"
        assert before[0]["users"] == ["1"] and before[0]["posts"] == ["1"], "Nothing was there to restore"
        run_job("threadnest_migrator", "scripts.migrate_database", migrator, host=restored)
        print("A dump restored into an empty database with matching rows, owners and grants", flush=True)
        assert request("DELETE", "/posts/" + str(post_id), token=token)[0] in (200, 204)
        docker("stop", database)
        assert request("GET", "/health/live")[0] == 200
        assert request("GET", "/health/ready")[0] == 503
        print("API login, writes, draft privacy, database permissions and failed-readiness checks passed", flush=True)
    except Exception:
        # These containers use synthetic accounts only. Do not print inspect/env output.
        for container in (api, database, restored):
            logs = docker("logs", "--tail", "20", container, check=False)
            print((logs.stdout + logs.stderr)[-8000:], flush=True)
        raise
    finally:
        docker("rm", "-f", api, database, restored, check=False)
        docker("network", "rm", network, check=False)


if __name__ == "__main__":
    main()

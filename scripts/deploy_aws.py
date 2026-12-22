#!/usr/bin/env python3
"""Set up the server, run its database jobs and restore dumps. Stack stages only preview unless --apply is given."""

import argparse
import json
import os
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGION = "ap-southeast-1"
PREFIX = "threadnest-demo-"
COPIES = ROOT / ".memory" / "move"
MACHINE_IMAGE = (
    "/aws/service/ecs/optimized-ami/amazon-linux-2023/arm64/recommended/image_id"
)
# One line per table: row count and checksum. Keep in step with move.yaml. ID counters are left out,
# because they aren't part of a snapshot and move on while members write.
FINGERPRINT = (
    "SELECT 'rows', relname, (xpath('/row/f/text()', query_to_xml(format("
    "'SELECT count(*) || '':'' || md5(coalesce(string_agg(t::text, '','' ORDER BY t::text COLLATE \"C\"), '''')) AS f FROM public.%I t'"
    ", relname), false, true, '')))[1]::text FROM pg_class"
    " WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace ORDER BY 2;"
)
DATABASE = (
    "db=$(docker ps -q --filter label=com.amazonaws.ecs.task-definition-family="
    + PREFIX
    + 'server-database); test -n "$db"\n'
)


def download_script(link, old_name):
    """Fetch the dump, then keep the current database under another name beside an empty one."""
    return f"""set -eu
{DATABASE}umask 077
curl -fsSo /tmp/restore.dump '{link}'
docker exec -i "$db" pg_restore --list < /tmp/restore.dump > /dev/null
docker exec "$db" psql -v ON_ERROR_STOP=1 -U threadnestadmin -d postgres \\
  -c 'ALTER DATABASE threadnest RENAME TO {old_name}' -c 'CREATE DATABASE threadnest'
"""


def restore_script():
    return f"""set -eu
{DATABASE}docker exec -i "$db" pg_restore --exit-on-error --single-transaction \\
  -U threadnestadmin -d threadnest < /tmp/restore.dump
rm /tmp/restore.dump
docker exec -i -e PGTZ=UTC "$db" psql -qAtX -F ' ' -v ON_ERROR_STOP=1 -U threadnestadmin -d threadnest <<'SQL'
{FINGERPRINT}
SQL
"""


def rows(text):
    return sorted(line for line in text.splitlines() if line.startswith("rows "))


class Setup:
    def __init__(self, profile, sleep=time.sleep):
        self.profile, self.sleep = profile, sleep

    def aws(self, *parts, text=False):
        command = ["aws", *parts, "--profile", self.profile, "--region", REGION]
        command += ["--output", "text" if text else "json"]
        environment = {**os.environ, "AWS_PAGER": ""}
        result = subprocess.run(
            command, stdout=subprocess.PIPE, text=True, env=environment, check=True
        ).stdout.strip()
        return result if text else json.loads(result or "{}")

    def outputs(self, stack):
        data = self.aws(
            "cloudformation", "describe-stacks", "--stack-name", PREFIX + stack
        )
        return {
            item["OutputKey"]: item["OutputValue"]
            for item in data["Stacks"][0].get("Outputs", [])
        }

    def exists(self, stack):
        stacks = self.aws("cloudformation", "describe-stacks")["Stacks"]
        return any(
            item["StackName"] == PREFIX + stack
            # A first preview leaves an empty stack in this state.
            and item["StackStatus"] != "REVIEW_IN_PROGRESS"
            for item in stacks
        )

    def deploy(self, stack, template, parameters, apply):
        """Preview a change set, or apply it. Parameters left out keep their value."""
        command = ["cloudformation", "deploy", "--stack-name", PREFIX + stack]
        command += ["--template-file", str(ROOT / "infra" / "aws" / template)]
        command += ["--capabilities", "CAPABILITY_IAM", "--no-fail-on-empty-changeset"]
        if not apply:
            command.append("--no-execute-changeset")
        if parameters:
            command += ["--parameter-overrides"]
            command += [f"{key}={value}" for key, value in parameters.items()]
        output = self.aws(
            *command, "--tags", "Project=Threadnest", "Environment=demo", text=True
        )
        print(output, flush=True)
        change_set = re.search(r"arn:aws:cloudformation:\S+:changeSet/\S+", output)
        if apply or not change_set:
            return
        changes = self.aws(
            "cloudformation", "describe-change-set", "--change-set-name", change_set[0]
        )["Changes"]
        for change in (item["ResourceChange"] for item in changes):
            print(
                change["Action"],
                change["LogicalResourceId"],
                change["ResourceType"],
                "replacement: " + change.get("Replacement", "-"),
            )
        print("Preview only. Run again with --apply to make these changes.")

    def job(self, task, fargate=False, environment=None):
        """Run one task to the end; every container must succeed."""
        foundation = self.outputs("foundation")
        cluster = foundation["ClusterArn"]
        command = ["ecs", "run-task", "--cluster", cluster, "--task-definition", task]
        command += ["--started-by", "threadnest-setup"]
        if fargate:
            network = {
                "subnets": foundation["PublicSubnets"].split(","),
                "securityGroups": [foundation["TaskSecurityGroup"]],
                "assignPublicIp": "ENABLED",
            }
            command += ["--launch-type", "FARGATE", "--network-configuration"]
            command.append(json.dumps({"awsvpcConfiguration": network}))
        else:
            command += ["--launch-type", "EC2"]
        if environment:
            overrides = [{"name": k, "value": v} for k, v in environment.items()]
            command += ["--overrides"]
            command.append(
                json.dumps(
                    {"containerOverrides": [{"name": "Dump", "environment": overrides}]}
                )
            )
        response = self.aws(*command)
        if response.get("failures") or not response.get("tasks"):
            raise RuntimeError("Task could not start: " + str(response.get("failures")))
        arn = response["tasks"][0]["taskArn"]
        print("Task started: " + arn, flush=True)
        for _ in range(90):
            current = self.aws(
                "ecs", "describe-tasks", "--cluster", cluster, "--tasks", arn
            )["tasks"][0]
            if current["lastStatus"] == "STOPPED":
                if any(item.get("exitCode") != 0 for item in current["containers"]):
                    raise RuntimeError(
                        "Task failed; read its log: " + current.get("stoppedReason", "")
                    )
                return arn.rsplit("/", 1)[1]
            self.sleep(5)
        raise TimeoutError("Task still running after 7 minutes: " + arn)

    def shell(self, script):
        """Run a script on the server as root, through Systems Manager."""
        server = self.outputs("server")["ServerId"]
        command = self.aws(
            *["ssm", "send-command", "--instance-ids", server],
            *["--document-name", "AWS-RunShellScript"],
            *["--parameters", json.dumps({"commands": [script]})],
        )["Command"]["CommandId"]
        for _ in range(120):
            self.sleep(3)
            result = self.aws(
                *["ssm", "get-command-invocation", "--command-id", command],
                *["--instance-id", server],
            )
            if result["Status"] == "Success":
                return result["StandardOutputContent"]
            if result["Status"] not in {"Pending", "InProgress", "Delayed"}:
                raise RuntimeError(
                    "Server command failed: " + result["StandardErrorContent"]
                )
        raise TimeoutError("Server command still running: " + command)

    def publish(self, image):
        details = json.loads(
            subprocess.check_output(["docker", "image", "inspect", image], text=True)
        )[0]
        if (details["Os"], details["Architecture"]) != ("linux", "arm64"):
            raise ValueError("Build and smoke-test a linux/arm64 image first")
        repository = self.outputs("foundation")["RepositoryUri"]
        registry, name = repository.split("/", 1)
        password = self.aws("ecr", "get-login-password", text=True)
        subprocess.run(
            ["docker", "login", "--username", "AWS", "--password-stdin", registry],
            input=password.encode(),
            check=True,
        )
        tag = datetime.now(UTC).strftime("setup-%Y%m%d-%H%M%S")
        subprocess.run(["docker", "tag", image, f"{repository}:{tag}"], check=True)
        subprocess.run(["docker", "push", f"{repository}:{tag}"], check=True)
        digest = self.aws(
            *["ecr", "describe-images", "--repository-name", name],
            *["--image-ids", "imageTag=" + tag],
        )["imageDetails"][0]["imageDigest"]
        print("Published: " + repository + "@" + digest, flush=True)

    def copy(self, freeze):
        """Dump the old RDS database to the backup bucket and keep its fingerprint here."""
        task = self.outputs("move")["CopyTaskArn"]
        choice = {"FREEZE": "yes" if freeze else "no"}
        run = self.job(task, fargate=True, environment=choice)
        group = self.outputs("foundation")["LogGroupName"]
        for _ in range(12):
            events = self.aws(
                *["logs", "filter-log-events", "--log-group-name", group],
                *["--log-stream-names", f"move/Dump/{run}", f"move/Upload/{run}"],
            )["events"]
            text = "\n".join(event["message"] for event in events)
            copied = re.search(r"^copied (move-\w+\.dump)$", text, re.MULTILINE)
            if copied and rows(text):
                COPIES.mkdir(parents=True, exist_ok=True)
                saved = COPIES / (copied[1] + ".rows")
                saved.write_text("\n".join(rows(text)) + "\n")
                print("Copied: " + copied[1], flush=True)
                return
            self.sleep(5)
        raise TimeoutError("The copy finished, but its log is incomplete")

    def restore(self, dump):
        """Replace the server's database with a dump. The old one stays under another name."""
        if not re.fullmatch(r"[\w-]+\.dump", dump):
            raise ValueError("Give the file name of a dump in the backup bucket")
        server = self.outputs("server")
        saved = COPIES / (dump + ".rows")
        if dump.startswith("move-") and not saved.is_file():
            raise ValueError("This copy's fingerprint is missing; make a new copy")
        if self.exists("server-api"):
            self.scale(0)
        link = self.aws(
            *["s3", "presign", f"s3://{server['BackupBucketName']}/{dump}"],
            *["--expires-in", "600"],
            text=True,
        )
        old_name = datetime.now(UTC).strftime("threadnest_until_%Y%m%d%H%M%S")
        self.shell(download_script(link, old_name))
        print("The previous database is kept as " + old_name, flush=True)
        self.job(server["BootstrapTaskArn"])
        restored = rows(self.shell(restore_script()))
        print("\n".join(restored), flush=True)
        if saved.is_file():
            different = set(restored) ^ set(rows(saved.read_text()))
            if different:
                raise RuntimeError(
                    "The restored data differs from the copy; the API stays off: "
                    + ", ".join(sorted(different))
                )
        self.job(server["MigrationTaskArn"])
        if self.exists("server-api"):
            self.scale(1)
        print("Restored " + dump, flush=True)

    def scale(self, count):
        service = self.outputs("server-api")["ServiceArn"]
        cluster = self.outputs("foundation")["ClusterArn"]
        choice = ["--cluster", cluster, "--service", service]
        self.aws("ecs", "update-service", *choice, "--desired-count", str(count))
        self.aws(
            *["ecs", "wait", "services-stable", "--cluster", cluster],
            *["--services", service],
        )


def main():
    stages = {
        "status": "print the server's outputs",
        "image": "publish --image and print its address",
        "server": "server.yaml; needs --image-uri the first time",
        "bootstrap": "create the database logins",
        "migrate": "apply migrations and grants",
        "service": "server-api.yaml",
        "stop": "turn the server's API off",
        "start": "turn it on again",
        "monitoring": "monitoring.yaml",
        "backup": "take a backup now",
        "restore": "replace the server's database with --dump",
        "move": "move.yaml, the temporary copy jobs",
        "copy": "copy the old database while the site keeps running",
        "final-copy": "make the old site read-only, then copy",
        "reopen": "allow writes on the old site again",
    }
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"{name:12}{text}" for name, text in stages.items()),
    )
    parser.add_argument("--profile", default="threadnest")
    parser.add_argument("--account-id", required=True, help="Refuse any other account")
    parser.add_argument("--stage", choices=stages, default="status")
    parser.add_argument("--apply", action="store_true", help="Make the stack changes")
    parser.add_argument("--image", default="threadnest-backend:dev")
    parser.add_argument("--image-uri", help="Published image, by digest")
    parser.add_argument("--dump", help="File name in the backup bucket")
    args = parser.parse_args()
    setup = Setup(args.profile)
    if setup.aws("sts", "get-caller-identity")["Account"] != args.account_id:
        raise ValueError("AWS account mismatch; nothing was changed")

    stage = args.stage
    if stage == "image":
        setup.publish(args.image)
    elif stage == "server":
        parameters = {"ImageUri": args.image_uri} if args.image_uri else {}
        if not setup.exists("server"):
            # Later updates keep this value, because a new one replaces the server.
            parameters["MachineImage"] = setup.aws(
                *["ssm", "get-parameter", "--name", MACHINE_IMAGE],
                *["--query", "Parameter.Value"],
                text=True,
            )
        setup.deploy("server", "server.yaml", parameters, args.apply)
    elif stage == "service":
        # Later on, releases choose the API's task.
        task = {"ApiTaskArn": setup.outputs("server")["ApiTaskArn"]}
        parameters = {} if setup.exists("server-api") else task
        setup.deploy("server-api", "server-api.yaml", parameters, args.apply)
    elif stage == "monitoring":
        server = setup.outputs("server")
        parameters = {
            "ServerId": server["ServerId"],
            "ServerAddress": server["Endpoint"].removeprefix("https://"),
        }
        setup.deploy("monitoring", "monitoring.yaml", parameters, args.apply)
    elif stage == "move":
        bucket = {"BackupBucketName": setup.outputs("server")["BackupBucketName"]}
        setup.deploy("move", "move.yaml", bucket, args.apply)
    elif stage in ("bootstrap", "migrate", "backup"):
        output = {"bootstrap": "Bootstrap", "migrate": "Migration", "backup": "Backup"}
        setup.job(setup.outputs("server")[output[stage] + "TaskArn"])
    elif stage in ("copy", "final-copy"):
        setup.copy(freeze=stage == "final-copy")
    elif stage in ("stop", "start"):
        setup.scale(1 if stage == "start" else 0)
    elif stage == "reopen":
        setup.job(setup.outputs("move")["ReopenTaskArn"], fargate=True)
    elif stage == "restore":
        if not args.dump:
            parser.error("--dump is required")
        setup.restore(args.dump)
    else:
        print(json.dumps(setup.outputs("server"), indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Release one CI-tested backend image to the existing demo; never bootstrap infrastructure."""

import argparse
import base64
import json
import os
import re
import subprocess
import time
from copy import deepcopy
from pathlib import Path
from urllib.request import urlopen

import boto3
from botocore.config import Config

REGION = "ap-southeast-1"
REPOSITORY = "Nathan0820/ThreadNest"
BRANCH = "refs/heads/sprint/10"


def verify_context(revision, environment=None):
    environment = os.environ if environment is None else environment
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Release revision must be a full Git commit SHA")
    if environment.get("GITHUB_ACTIONS") == "true" and (
        environment.get("GITHUB_EVENT_NAME") != "push"
        or environment.get("GITHUB_REF") != BRANCH
        or environment.get("GITHUB_REPOSITORY") != REPOSITORY
        or environment.get("GITHUB_SHA") != revision
    ):
        raise ValueError(
            "Only the matching sprint/10 push may release from GitHub Actions"
        )


def api_policies(bucket_arn, account, sender):
    """The only AWS access the API may have; keep in step with ApiTaskRole in server.yaml."""
    statements = {
        "PostPhotos": {
            "Effect": "Allow",
            "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
            "Resource": bucket_arn + "/posts/*",
        },
        "SendEmail": {
            "Effect": "Allow",
            "Action": ["ses:SendEmail"],
            "Resource": f"arn:aws:ses:{REGION}:{account}:identity/*",
            "Condition": {"StringEquals": {"ses:FromAddress": sender}},
        },
    }
    return {
        name: {"Version": "2012-10-17", "Statement": [statement]}
        for name, statement in statements.items()
    }


def release_definition(definition, image_uri, family, revision, task_role=None):
    """Clone baseline configuration without copying server-generated ECS attributes."""
    allowed = {
        "taskRoleArn",
        "executionRoleArn",
        "networkMode",
        "containerDefinitions",
        "volumes",
        "placementConstraints",
        "requiresCompatibilities",
        "cpu",
        "memory",
        "pidMode",
        "ipcMode",
        "proxyConfiguration",
        "inferenceAccelerators",
        "ephemeralStorage",
        "runtimePlatform",
        "enableFaultInjection",
    }
    result = {
        key: deepcopy(value) for key, value in definition.items() if key in allowed
    }
    if definition.get("taskRoleArn") != task_role:
        raise ValueError(
            "Only the API may have a task role, and only the one from the server stack"
        )
    containers = result.get("containerDefinitions", [])
    if len(containers) != 1 or not containers[0].get("readonlyRootFilesystem"):
        raise ValueError("Expected one read-only application container")
    containers[0]["image"] = image_uri
    result["family"] = family
    result["tags"] = [
        {"key": "Project", "value": "Threadnest"},
        {"key": "Environment", "value": "demo"},
        {"key": "Revision", "value": revision},
    ]
    return result


class Release:
    def __init__(self, session, account, prefix="threadnest-demo", sleep=time.sleep):
        self.account, self.prefix, self.sleep = account, prefix, sleep
        options = Config(
            retries={"mode": "standard", "max_attempts": 5},
            connect_timeout=10,
            read_timeout=30,
        )
        self.sts = session.client("sts", region_name=REGION, config=options)
        self.cf = session.client("cloudformation", region_name=REGION, config=options)
        self.ecs = session.client("ecs", region_name=REGION, config=options)
        self.ecr = session.client("ecr", region_name=REGION, config=options)
        self.iam = session.client("iam", region_name=REGION, config=options)

    def stack(self, name):
        return self.cf.describe_stacks(StackName=self.prefix + "-" + name)["Stacks"][0]

    @staticmethod
    def outputs(stack):
        return {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}

    def prepare(self):
        if self.sts.get_caller_identity()["Account"] != self.account:
            raise ValueError("AWS account mismatch; no release changes made")
        foundation = self.outputs(self.stack("foundation"))
        server = self.outputs(self.stack("server"))
        service = self.stack("server-api")
        if service["StackStatus"] not in {
            "CREATE_COMPLETE",
            "UPDATE_COMPLETE",
            "UPDATE_ROLLBACK_COMPLETE",
        }:
            raise RuntimeError("The existing service stack is not ready for an update")
        repository = foundation["RepositoryUri"]
        if not repository.startswith(
            self.account + ".dkr.ecr." + REGION + ".amazonaws.com/"
        ):
            raise ValueError(
                "ECR repository does not belong to the expected account and region"
            )
        if not re.fullmatch(r"https://\d{1,3}(\.\d{1,3}){3}", server["Endpoint"]):
            raise ValueError("Unexpected server address")
        self.check_task_role(foundation, server)
        return foundation, server, service

    def check_task_role(self, foundation, server):
        role, bucket = server.get("ApiTaskRoleArn"), foundation.get("MediaBucketArn")
        sender = server.get("MailFrom")
        if not role or not bucket or not sender:
            raise ValueError(
                "Update the foundation and server stacks first; see infra/aws/one-server.md"
            )
        expected = api_policies(bucket, self.account, sender)
        name = role.rsplit("/", 1)[1]
        attached = self.iam.list_attached_role_policies(RoleName=name)
        inline = self.iam.list_role_policies(RoleName=name)["PolicyNames"]
        if (
            attached["AttachedPolicies"]
            or sorted(inline) != sorted(expected)
            or any(
                self.iam.get_role_policy(RoleName=name, PolicyName=policy)[
                    "PolicyDocument"
                ]
                != document
                for policy, document in expected.items()
            )
        ):
            raise ValueError(
                "The API task role must allow exactly post photos and email"
            )

    def publish(self, local_image, repository, revision):
        image = json.loads(
            subprocess.check_output(
                ["docker", "image", "inspect", local_image], text=True
            )
        )[0]
        if (image["Os"], image["Architecture"]) != ("linux", "arm64"):
            raise ValueError("Only the CI-tested Linux arm64 image can be released")
        if (
            image.get("Config", {})
            .get("Labels", {})
            .get("org.opencontainers.image.revision")
            != revision
        ):
            raise ValueError("Image revision label does not match the CI commit")
        authorization = self.ecr.get_authorization_token()["authorizationData"][0]
        username, password = (
            base64.b64decode(authorization["authorizationToken"]).decode().split(":", 1)
        )
        registry = repository.split("/")[0]
        subprocess.run(
            ["docker", "login", "--username", username, "--password-stdin", registry],
            input=password.encode(),
            check=True,
        )
        run = os.environ.get("GITHUB_RUN_ID", str(time.time_ns()))
        attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
        if not run.isdigit() or not attempt.isdigit():
            raise ValueError("Invalid release run identifier")
        tag = f"git-{revision}-{run}-{attempt}"
        target = repository + ":" + tag
        subprocess.run(["docker", "tag", local_image, target], check=True)
        subprocess.run(["docker", "push", target], check=True)
        digest = self.ecr.describe_images(
            repositoryName=repository.split("/", 1)[1], imageIds=[{"imageTag": tag}]
        )["imageDetails"][0]["imageDigest"]
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            raise ValueError("ECR did not return a valid immutable digest")
        return repository + "@" + digest

    def register(self, baseline_arn, image_uri, kind, revision, task_role=None):
        definition = self.ecs.describe_task_definition(taskDefinition=baseline_arn)[
            "taskDefinition"
        ]
        payload = release_definition(
            definition, image_uri, self.prefix + "-cd-" + kind, revision, task_role
        )
        return self.ecs.register_task_definition(**payload)["taskDefinition"][
            "taskDefinitionArn"
        ]

    def migrate(self, foundation, task_arn):
        response = self.ecs.run_task(
            cluster=foundation["ClusterArn"],
            taskDefinition=task_arn,
            launchType="EC2",
            startedBy="threadnest-cd",
        )
        if response.get("failures") or len(response.get("tasks", [])) != 1:
            raise RuntimeError("Migration task could not start; service update blocked")
        arn = response["tasks"][0]["taskArn"]
        print("Migration task: " + arn, flush=True)
        stopped = False
        try:
            for _ in range(90):
                result = self.ecs.describe_tasks(
                    cluster=foundation["ClusterArn"], tasks=[arn]
                )
                if result.get("failures") or len(result.get("tasks", [])) != 1:
                    raise RuntimeError(
                        "Migration task status unavailable; service update blocked"
                    )
                task = result["tasks"][0]
                if task["lastStatus"] == "STOPPED":
                    stopped = True
                    containers = task.get("containers", [])
                    if len(containers) != 1 or containers[0].get("exitCode") != 0:
                        raise RuntimeError(
                            "Migration failed; service update blocked. Inspect the migration log group."
                        )
                    return
                self.sleep(10)
            raise TimeoutError("Migration exceeded 15 minutes; service update blocked")
        finally:
            if not stopped:
                self.ecs.stop_task(
                    cluster=foundation["ClusterArn"],
                    task=arn,
                    reason="CD migration interrupted or timed out",
                )

    def update_service(self, service, api_arn):
        self.cf.update_stack(
            StackName=service["StackName"],
            UsePreviousTemplate=True,
            Parameters=[
                {
                    "ParameterKey": item["ParameterKey"],
                    **(
                        {"ParameterValue": api_arn}
                        if item["ParameterKey"] == "ApiTaskArn"
                        else {"UsePreviousValue": True}
                    ),
                }
                for item in service["Parameters"]
            ],
        )
        self.cf.get_waiter("stack_update_complete").wait(
            StackName=service["StackName"],
            WaiterConfig={"Delay": 10, "MaxAttempts": 180},
        )
        updated = self.stack("server-api")
        parameters = {
            item["ParameterKey"]: item["ParameterValue"]
            for item in updated["Parameters"]
        }
        if parameters.get("ApiTaskArn") != api_arn:
            raise RuntimeError("Service stack is not using the expected release task")
        service_arn = self.outputs(updated)["ServiceArn"]
        cluster_arn = service_arn.rsplit("/", 1)[0].replace(":service/", ":cluster/")
        self.wait_for_rollout(cluster_arn, service_arn, api_arn)

    def wait_for_rollout(self, cluster_arn, service_arn, api_arn):
        # The stack update can finish before DescribeServices catches up.
        for attempt in range(13):
            if attempt:
                self.sleep(10)
            observed = self.ecs.describe_services(
                cluster=cluster_arn, services=[service_arn]
            )
            services = observed.get("services", [])
            if observed.get("failures") or len(services) != 1:
                raise RuntimeError("Could not verify the deployed ECS service")
            primary = [
                item
                for item in services[0].get("deployments", [])
                if item.get("status") == "PRIMARY"
            ]
            if len(primary) != 1:
                detail = f"primary deployments={len(primary)}"
                continue
            task = primary[0].get("taskDefinition")
            state = primary[0].get("rolloutState")
            running = primary[0].get("runningCount", 0)
            detail = f"task={task}, rolloutState={state}, runningCount={running}"
            if task == api_arn and state == "COMPLETED" and running > 0:
                return
            if task == api_arn and state == "FAILED":
                break
        raise RuntimeError(
            f"ECS is not running the expected completed release {api_arn}: {detail}"
        )

    def deploy(self, prepared, image_uri, revision):
        foundation, server, service = prepared
        api = self.register(
            server["ApiTaskArn"], image_uri, "api", revision, server["ApiTaskRoleArn"]
        )
        migration = self.register(
            server["MigrationTaskArn"], image_uri, "migrate", revision
        )
        previous = next(
            item["ParameterValue"]
            for item in service["Parameters"]
            if item["ParameterKey"] == "ApiTaskArn"
        )
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a") as handle:
                handle.write(
                    f"## Backend release\n\n- Commit: `{revision}`\n- Image: `{image_uri}`\n- Previous API task (rollback): `{previous}`\n- New API task: `{api}`\n- Migration task: `{migration}`\n"
                )
        self.migrate(foundation, migration)
        self.update_service(service, api)
        endpoint = server["Endpoint"]
        with urlopen(endpoint + "/health/ready", timeout=15) as response:
            if response.status != 200 or json.load(response) != {"status": "ok"}:
                raise RuntimeError("Release readiness check failed")
        print(
            json.dumps(
                {
                    "revision": revision,
                    "image": image_uri,
                    "endpoint": endpoint,
                    "api_task": api,
                }
            ),
            flush=True,
        )
        if summary:
            with Path(summary).open("a") as handle:
                handle.write(
                    f"- Result: deployment and readiness passed\n- Endpoint: {endpoint}\n"
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--profile",
        help="Optional local profile; GitHub uses OIDC environment credentials",
    )
    parser.add_argument("--image", default="threadnest-backend:dev")
    parser.add_argument(
        "--prefix", default="threadnest-demo", choices=["threadnest-demo"]
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Inspect identity and existing stack metadata without releasing",
    )
    args = parser.parse_args()
    verify_context(args.revision)
    session = boto3.Session(profile_name=args.profile)
    release = Release(session, args.account_id, args.prefix)
    prepared = release.prepare()
    if args.check_only:
        print(
            "Identity and existing foundation/server/server-api stack checks passed; no release changes made."
        )
        return
    uri = release.publish(args.image, prepared[0]["RepositoryUri"], args.revision)
    release.deploy(prepared, uri, args.revision)


if __name__ == "__main__":
    main()

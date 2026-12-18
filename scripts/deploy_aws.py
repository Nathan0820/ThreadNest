#!/usr/bin/env python3
"""Deploy the demo in explicit stages; AWS credentials stay in the local CLI profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="threadnest")
    parser.add_argument("--region", default="ap-southeast-1", choices=["ap-southeast-1"])
    parser.add_argument("--account-id", required=True, help="Expected AWS account; refuse a mismatch")
    parser.add_argument("--stage", choices=["all", "foundation", "image", "tasks", "bootstrap", "migrate", "service", "status"], default="status")
    parser.add_argument("--image", default="threadnest-backend:aws-demo")
    parser.add_argument("--image-uri", help="Previously published ECR digest, required for tasks/service stages")
    parser.add_argument("--prefix", default="threadnest-demo")
    parser.add_argument("--postgres-version", default="18.7")
    args = parser.parse_args()
    environment = {**os.environ, "AWS_PAGER": ""}

    def aws(*parts, json_output=True, region=None):
        command = ["aws", *parts, "--profile", args.profile, "--region", region or args.region]
        if json_output:
            command += ["--output", "json"]
            result = subprocess.run(command, check=True, capture_output=True, text=True, env=environment)
            return json.loads(result.stdout) if result.stdout.strip() else {}
        subprocess.run(command, check=True, env=environment)

    identity = aws("sts", "get-caller-identity")
    if identity["Account"] != args.account_id:
        raise RuntimeError("AWS account mismatch; no deployment changes made")
    foundation = args.prefix + "-foundation"
    tasks = args.prefix + "-tasks"
    service = args.prefix + "-service"

    def outputs(stack):
        data = aws("cloudformation", "describe-stacks", "--stack-name", stack)
        return {o["OutputKey"]: o["OutputValue"] for o in data["Stacks"][0].get("Outputs", [])}

    def deploy(name, template, parameters):
        print("Deploying " + name, flush=True)
        aws("cloudformation", "deploy", "--stack-name", name,
            "--template-file", str(ROOT / "infra" / "aws" / (template + ".json")),
            "--capabilities", "CAPABILITY_IAM", "--no-fail-on-empty-changeset",
            "--parameter-overrides", *[k + "=" + v for k, v in parameters.items()],
            "--tags", "Project=Threadnest", "Environment=demo", json_output=False)

    def publish():
        image = json.loads(subprocess.check_output(["docker", "image", "inspect", args.image], text=True))[0]
        if image["Architecture"] != "amd64" or image["Os"] != "linux":
            raise RuntimeError("Build and smoke-test a linux/amd64 image before publishing")
        # Registry creation can finish while RDS is still provisioning.
        resource = aws("cloudformation", "describe-stack-resource", "--stack-name", foundation, "--logical-resource-id", "Repository")["StackResourceDetail"]
        repository = aws("ecr", "describe-repositories", "--repository-names", resource["PhysicalResourceId"])["repositories"][0]["repositoryUri"]
        registry = repository.split("/")[0]
        # Token flows directly to docker stdin; never print or persist it ourselves.
        token = subprocess.check_output(["aws", "ecr", "get-login-password", "--profile", args.profile, "--region", args.region], env=environment)
        subprocess.run(["docker", "login", "--username", "AWS", "--password-stdin", registry], input=token, check=True)
        tag = datetime.now(timezone.utc).strftime("demo-%Y%m%d-%H%M%S-") + image["Id"].split(":")[1][:12]
        target = repository + ":" + tag
        subprocess.run(["docker", "tag", args.image, target], check=True)
        subprocess.run(["docker", "push", target], check=True)
        digest = aws("ecr", "describe-images", "--repository-name", repository.split("/", 1)[1], "--image-ids", "imageTag=" + tag)["imageDetails"][0]["imageDigest"]
        uri = repository + "@" + digest
        print("Published immutable image: " + uri, flush=True)
        return uri

    def job(key):
        state = outputs(foundation)
        task = outputs(tasks)[key + "TaskArn"]
        network = {"awsvpcConfiguration": {"subnets": state["PublicSubnets"].split(","), "securityGroups": [state["TaskSecurityGroup"]], "assignPublicIp": "ENABLED"}}
        response = aws("ecs", "run-task", "--cluster", state["ClusterArn"], "--launch-type", "FARGATE", "--platform-version", "LATEST", "--task-definition", task, "--network-configuration", json.dumps(network), "--started-by", "threadnest-deployment")
        if response.get("failures") or not response.get("tasks"):
            raise RuntimeError("Could not start " + key + ": " + json.dumps(response.get("failures")))
        arn = response["tasks"][0]["taskArn"]
        print(key + " job started: " + arn, flush=True)
        stopped = False
        try:
            for _ in range(90):
                data = aws("ecs", "describe-tasks", "--cluster", state["ClusterArn"], "--tasks", arn)
                current = data["tasks"][0]
                if current["lastStatus"] == "STOPPED":
                    stopped = True
                    containers = current.get("containers", [])
                    if len(containers) != 1 or containers[0].get("exitCode") != 0:
                        print(json.dumps({"reason": current.get("stoppedReason"), "containers": [{k: c.get(k) for k in ("name", "exitCode", "reason")} for c in containers]}), flush=True)
                        raise RuntimeError(key + " job failed; service deployment blocked. Check CloudWatch " + state["LogGroupName"])
                    print(key + " job passed", flush=True)
                    return
                time.sleep(10)
            raise TimeoutError(key + " job did not finish within 15 minutes")
        finally:
            if not stopped:
                aws("ecs", "stop-task", "--cluster", state["ClusterArn"], "--task", arn, "--reason", "Deployment job timed out or interrupted")

    stage = args.stage
    if stage == "all":
        # Refuse wrong architecture before starting the billable database.
        image = json.loads(subprocess.check_output(["docker", "image", "inspect", args.image], text=True))[0]
        if image["Architecture"] != "amd64" or image["Os"] != "linux":
            raise RuntimeError("A tested linux/amd64 image is required")
    if stage in ("foundation", "all"):
        plan = aws("freetier", "get-account-plan-state", region="us-east-1")
        if plan.get("accountPlanType") != "FREE" or plan.get("accountPlanStatus") != "ACTIVE":
            raise RuntimeError("Expected an active AWS Free Plan; no automatic account upgrade is allowed")
        # First-use service-linked roles can exist before IAM has propagated them.
        linked_roles = (
            ("AWSServiceRoleForECS", "ecs.amazonaws.com"),
            ("AWSServiceRoleForElasticLoadBalancing", "elasticloadbalancing.amazonaws.com"),
            ("AWSServiceRoleForApplicationAutoScaling_ECSService", "ecs.application-autoscaling.amazonaws.com"),
        )
        created = False
        for role, service_name in linked_roles:
            try:
                aws("iam", "get-role", "--role-name", role)
            except subprocess.CalledProcessError as error:
                if "NoSuchEntity" not in error.stderr:
                    raise
                aws("iam", "create-service-linked-role", "--aws-service-name", service_name)
                created = True
        if created:
            print("Waiting briefly for first-use service-linked role propagation", flush=True)
            time.sleep(20)
        deploy(foundation, "foundation", {"PostgresVersion": args.postgres_version})
    uri = args.image_uri
    if stage in ("image", "all"):
        uri = publish()
    if stage in ("tasks", "all"):
        if not uri or "@sha256:" not in uri:
            raise RuntimeError("--image-uri must be an immutable ECR digest")
        deploy(tasks, "tasks", {"FoundationStack": foundation, "ImageUri": uri})
    if stage == "bootstrap":
        job("Bootstrap")
    if stage == "all":
        # Only first deployment needs master access. Explicit bootstrap stage repairs interrupted setup.
        existing = aws("cloudformation", "list-stacks", "--stack-status-filter", "CREATE_COMPLETE", "UPDATE_COMPLETE")
        service_exists = any(s["StackName"] == service for s in existing.get("StackSummaries", []))
        if not service_exists:
            job("Bootstrap")
    if stage in ("migrate", "all"):
        job("Migration")
    if stage in ("service", "all"):
        deploy(service, "service", {"FoundationStack": foundation, "ApiTaskArn": outputs(tasks)["ApiTaskArn"]})
    if stage in ("status", "service", "all"):
        print(json.dumps(outputs(service), indent=2), flush=True)
    if stage in ("all", "image"):
        print("Release image: " + uri, flush=True)


if __name__ == "__main__":
    main()

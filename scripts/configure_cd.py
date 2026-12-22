#!/usr/bin/env python3
"""Render and validate CD policies; --apply configures the deployment identity and GitHub environment."""

import argparse
import json
import subprocess
from pathlib import Path
from string import Template

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "Nathan0820/ThreadNest"
ENVIRONMENT = "threadnest"
ROLE = "threadnest-demo-github-cd"


def github(path, method="GET", body=None):
    command = ["gh", "api", "repos/" + REPOSITORY + "/" + path, "--method", method]
    if body is not None:
        command += ["--input", "-"]
    result = subprocess.run(
        command,
        input=json.dumps(body) if body is not None else None,
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def require_provider_actions(policy, schema):
    """Fail closed if CloudFormation needs an action absent from the release policy."""
    granted = set()
    for statement in policy["Statement"]:
        if statement.get("Effect") == "Allow":
            actions = statement.get("Action", [])
            granted.update([actions] if isinstance(actions, str) else actions)
    required = set()
    for handler in ["read", "update"]:
        required.update(schema["handlers"][handler]["permissions"])
    missing = sorted(required - granted)
    if missing:
        raise ValueError(
            "CloudFormation provider actions missing from deployment policy: "
            + ", ".join(missing)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="threadnest")
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=ROOT / ".memory" / "cd")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name="ap-southeast-1")
    if session.client("sts").get_caller_identity()["Account"] != args.account_id:
        raise ValueError("AWS account mismatch")
    cf, ecs, iam = (
        session.client("cloudformation"),
        session.client("ecs"),
        session.client("iam"),
    )
    stacks = {
        name: cf.describe_stacks(StackName="threadnest-demo-" + name)["Stacks"][0]
        for name in ["foundation", "tasks", "service"]
    }
    outputs = {
        name: {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
        for name, stack in stacks.items()
    }
    roles = {
        kind: ecs.describe_task_definition(
            taskDefinition=outputs["tasks"][kind + "TaskArn"]
        )["taskDefinition"]["executionRoleArn"]
        for kind in ["Api", "Migration"]
    }
    infra_name = cf.describe_stack_resource(
        StackName=stacks["service"]["StackName"], LogicalResourceId="InfrastructureRole"
    )["StackResourceDetail"]["PhysicalResourceId"]
    oidc = github("actions/oidc/customization/sub")
    if not oidc.get("use_default"):
        raise ValueError("Custom OIDC claims require an explicit trust-policy review")
    # New GitHub repositories use immutable owner/repository IDs in the subject prefix.
    subject = oidc.get("sub_claim_prefix")
    if not subject:
        if oidc.get("use_immutable_subject"):
            raise ValueError("GitHub did not return the immutable OIDC subject prefix")
        subject = "repo:" + REPOSITORY
    foundation = outputs["foundation"]
    cluster = foundation["ClusterArn"]
    bindings = {
        "AccountId": args.account_id,
        "SubjectPrefix": subject,
        "FoundationStackArn": stacks["foundation"]["StackId"],
        "TasksStackArn": stacks["tasks"]["StackId"],
        "ServiceStackArn": stacks["service"]["StackId"],
        "RepositoryArn": foundation["RepositoryArn"],
        "ClusterArn": cluster,
        "ClusterTaskArn": cluster.replace(":cluster/", ":task/") + "/*",
        "ServiceArn": outputs["service"]["ServiceArn"],
        "ServiceDeploymentArn": outputs["service"]["ServiceArn"].replace(
            ":service/", ":service-deployment/"
        )
        + "/*",
        "ServiceRevisionArn": outputs["service"]["ServiceArn"].replace(
            ":service/", ":service-revision/"
        )
        + "/*",
        "ApiExecutionRoleArn": roles["Api"],
        "MigrationExecutionRoleArn": roles["Migration"],
        "ApiTaskRoleArn": outputs["tasks"]["ApiTaskRoleArn"],
        "InfrastructureRoleArn": "arn:aws:iam::"
        + args.account_id
        + ":role/"
        + infra_name,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    policies = {}
    analyzer = session.client("accessanalyzer")
    for kind in ["trust", "permissions"]:
        document = json.loads(
            Template(
                (ROOT / "infra" / "aws" / ("cd-" + kind + ".json")).read_text()
            ).substitute(bindings)
        )
        if kind == "permissions":
            schema = json.loads(
                cf.describe_type(
                    Type="RESOURCE", TypeName="AWS::ECS::ExpressGatewayService"
                )["Schema"]
            )
            require_provider_actions(document, schema)
        policies[kind] = document
        path = args.output_dir / (kind + ".json")
        path.write_text(json.dumps(document, indent=2) + "\n")
        parameters = {
            "policyDocument": path.read_text(),
            "policyType": "RESOURCE_POLICY" if kind == "trust" else "IDENTITY_POLICY",
        }
        if kind == "trust":
            parameters["validatePolicyResourceType"] = (
                "AWS::IAM::AssumeRolePolicyDocument"
            )
        findings = analyzer.validate_policy(**parameters)["findings"]
        print(json.dumps({"policy": str(path), "findings": findings}), flush=True)
        if any(
            item["findingType"] in {"ERROR", "SECURITY_WARNING"} for item in findings
        ):
            raise ValueError("Policy validation requires correction before applying")
    if not args.apply:
        print(
            "Policies rendered and validated. No AWS or GitHub configuration changes made."
        )
        return
    # Branch rules are installed before any AWS trust or permissions are attached.
    github(
        "environments/" + ENVIRONMENT,
        "PUT",
        {
            "deployment_branch_policy": {
                "protected_branches": False,
                "custom_branch_policies": True,
            }
        },
    )
    rules = github("environments/" + ENVIRONMENT + "/deployment-branch-policies")[
        "branch_policies"
    ]
    if any(
        rule["name"] != "sprint/8" or rule.get("type", "branch") != "branch"
        for rule in rules
    ):
        raise ValueError(
            "Unexpected existing deployment rules; refusing to widen the deployment environment"
        )
    if not rules:
        github(
            "environments/" + ENVIRONMENT + "/deployment-branch-policies",
            "POST",
            {"name": "sprint/8", "type": "branch"},
        )
    provider = (
        "arn:aws:iam::"
        + args.account_id
        + ":oidc-provider/token.actions.githubusercontent.com"
    )
    providers = iam.list_open_id_connect_providers()["OpenIDConnectProviderList"]
    if not any(item["Arn"] == provider for item in providers):
        iam.create_open_id_connect_provider(
            Url="https://token.actions.githubusercontent.com",
            ClientIDList=["sts.amazonaws.com"],
            Tags=[{"Key": "Project", "Value": "Threadnest"}],
        )
    elif (
        "sts.amazonaws.com"
        not in iam.get_open_id_connect_provider(OpenIDConnectProviderArn=provider)[
            "ClientIDList"
        ]
    ):
        raise ValueError(
            "Existing OIDC provider does not support the required audience"
        )
    try:
        role = iam.get_role(RoleName=ROLE)["Role"]
        tags = {item["Key"]: item["Value"] for item in role.get("Tags", [])}
        if tags.get("ManagedBy") != "ThreadnestCD":
            raise ValueError(
                "Refusing to change an existing role not owned by this setup"
            )
        iam.update_assume_role_policy(
            RoleName=ROLE, PolicyDocument=json.dumps(policies["trust"])
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchEntity":
            raise
        iam.create_role(
            RoleName=ROLE,
            AssumeRolePolicyDocument=json.dumps(policies["trust"]),
            MaxSessionDuration=3600,
            Description="GitHub OIDC release access for the Threadnest sprint/8 demo",
            Tags=[
                {"Key": "Project", "Value": "Threadnest"},
                {"Key": "ManagedBy", "Value": "ThreadnestCD"},
            ],
        )
    iam.put_role_policy(
        RoleName=ROLE,
        PolicyName="ThreadnestBackendRelease",
        PolicyDocument=json.dumps(policies["permissions"]),
    )
    values = {
        "AWS_ROLE_ARN": "arn:aws:iam::" + args.account_id + ":role/" + ROLE,
        "AWS_ACCOUNT_ID": args.account_id,
    }
    for name, value in values.items():
        existing = github("environments/" + ENVIRONMENT + "/variables")["variables"]
        method = "PATCH" if any(item["name"] == name for item in existing) else "POST"
        suffix = "/" + name if method == "PATCH" else ""
        github(
            "environments/" + ENVIRONMENT + "/variables" + suffix,
            method,
            {"name": name, "value": value},
        )
    print(
        "OIDC role, sprint/8-only environment, and non-secret deployment variables configured. No app release performed."
    )


if __name__ == "__main__":
    main()

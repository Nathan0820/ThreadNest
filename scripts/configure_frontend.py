#!/usr/bin/env python3
"""Configure frontend-only Amplify hosting in Tokyo with log-only execution roles."""

import argparse
import json
import subprocess
from pathlib import Path
from string import Template

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
APP = "threadnest"
REGION = "ap-northeast-1"


def validate(analyzer, document, trust=False):
    parameters = {
        "policyDocument": json.dumps(document),
        "policyType": "RESOURCE_POLICY" if trust else "IDENTITY_POLICY",
    }
    if trust:
        parameters["validatePolicyResourceType"] = "AWS::IAM::AssumeRolePolicyDocument"
    findings = analyzer.validate_policy(**parameters)["findings"]
    print(json.dumps({"findings": findings}), flush=True)
    if any(item["findingType"] in {"ERROR", "SECURITY_WARNING"} for item in findings):
        raise ValueError("IAM validation failed; no policy may be attached")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--profile", default="threadnest")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    if session.client("sts").get_caller_identity()["Account"] != args.account_id:
        raise ValueError("AWS account mismatch")
    iam, amplify, analyzer = (
        session.client("iam"),
        session.client("amplifygen3"),
        session.client("accessanalyzer"),
    )
    directory = ROOT / ".memory" / "frontend"
    directory.mkdir(parents=True, exist_ok=True)
    permissions = json.loads(
        Template(
            (ROOT / "infra/aws/frontend-runtime-permissions.json").read_text()
        ).substitute(AccountId=args.account_id)
    )
    validate(analyzer, permissions)
    (directory / "permissions.json").write_text(json.dumps(permissions, indent=2))
    roles = {}
    for environment in ["preview", "production"]:
        trust = json.loads(
            Template(
                (ROOT / "infra/aws/frontend-runtime-trust.json").read_text()
            ).substitute(AccountId=args.account_id, EnvironmentName=environment)
        )
        validate(analyzer, trust, trust=True)
        (directory / (environment + "-trust.json")).write_text(
            json.dumps(trust, indent=2)
        )
        roles[environment] = ("threadnest-frontend-" + environment, trust)
    if not args.apply:
        print(
            "Frontend execution policies rendered and validated; no resources created."
        )
        return
    for name, trust in roles.values():
        try:
            existing = iam.get_role(RoleName=name)["Role"]
            if {item["Key"]: item["Value"] for item in existing.get("Tags", [])}.get(
                "ManagedBy"
            ) != "ThreadnestCD":
                raise ValueError("Refusing to adopt an unrelated execution role")
        except ClientError as error:
            if error.response["Error"]["Code"] != "NoSuchEntity":
                raise
            iam.create_role(
                RoleName=name,
                AssumeRolePolicyDocument=json.dumps(trust),
                Tags=[
                    {"Key": "Project", "Value": "Threadnest"},
                    {"Key": "ManagedBy", "Value": "ThreadnestCD"},
                ],
            )
        iam.update_assume_role_policy(RoleName=name, PolicyDocument=json.dumps(trust))
        iam.put_role_policy(
            RoleName=name,
            PolicyName="FrontendLogsOnly",
            PolicyDocument=json.dumps(permissions),
        )
    try:
        app = amplify.get_app(AppName=APP)
        tags = amplify.list_tags_for_resource(ResourceArn=app["AppArn"])["Tags"]
        if tags.get("ManagedBy") != "ThreadnestCD" or app.get("Backend"):
            raise ValueError(
                "Refusing to adopt an unrelated or backend-enabled Amplify app"
            )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        amplify.create_app(
            AppName=APP,
            Web={
                "BuildConfig": {
                    "InstallCommand": "npm ci --include=dev",
                    "BuildCommand": "npm run build:hosting",
                    "OutputDirectory": ".amplify",
                }
            },
            DefaultEnvironmentsConfiguration=[
                {
                    "EnvironmentType": env.upper(),
                    "EnvironmentPermissionsConfig": {
                        "ExecutionRoleArn": "arn:aws:iam::"
                        + args.account_id
                        + ":role/"
                        + roles[env][0],
                        "PermissionMode": "SCOPED",
                    },
                }
                for env in roles
            ],
            Tags={"Project": "Threadnest", "ManagedBy": "ThreadnestCD"},
        )
    backend = session.client(
        "cloudformation", region_name="ap-southeast-1"
    ).describe_stacks(StackName="threadnest-demo-server")["Stacks"][0]
    outputs = {item["OutputKey"]: item["OutputValue"] for item in backend["Outputs"]}
    endpoint = outputs["Endpoint"]
    # Releases only add to these settings, so the deploy role never needs to read the secret.
    secret = session.client(
        "secretsmanager", region_name="ap-southeast-1"
    ).get_secret_value(SecretId=outputs["GatewaySecretArn"])["SecretString"]
    variables = [
        {
            "Key": "GATEWAY_SECRET",
            "Value": secret,
            "Type": "SENSITIVE",
            "Scope": "RUNTIME",
        },
        {"Key": "API_BASE_URL", "Value": endpoint, "Type": "PLAINTEXT", "Scope": "ALL"},
        {"Key": "NODE_ENV", "Value": "production", "Type": "PLAINTEXT", "Scope": "ALL"},
    ]
    aliases = amplify.list_aliases(AppName=APP, EnvironmentName="preview")["Aliases"]
    urls = [a["Url"] for a in aliases if a["Type"] == "ENVIRONMENT"]
    if urls:
        variables.append(
            {
                "Key": "APP_ORIGIN",
                "Value": urls[0].rstrip("/"),
                "Type": "PLAINTEXT",
                "Scope": "ALL",
            }
        )
    amplify.put_environment_variables(
        AppName=APP, EnvironmentName="preview", EnvironmentVariables=variables
    )
    for name, value in {
        "AWS_FRONTEND_REGION": REGION,
        "AMPLIFY_APP_NAME": APP,
        "AMPLIFY_ENVIRONMENT": "preview",
    }.items():
        subprocess.run(
            [
                "gh",
                "variable",
                "set",
                name,
                "--repo",
                "Nathan0820/ThreadNest",
                "--env",
                "threadnest",
                "--body",
                value,
            ],
            check=True,
        )
    print(
        json.dumps(
            {
                "app": APP,
                "region": REGION,
                "environment": "preview",
                "backend": endpoint,
                "urls": urls,
                "deployed": False,
            }
        )
    )


if __name__ == "__main__":
    main()

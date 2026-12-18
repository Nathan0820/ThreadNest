#!/usr/bin/env python3
"""Package and deploy the CI-tested Next.js artifact to the Tokyo preview environment."""

import argparse
import base64
import hashlib
import json
import os
import platform
import re
import time
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import boto3
from botocore.config import Config

APP = "threadnest"
ENVIRONMENT = "preview"
REGION = "ap-northeast-1"
ROOT = Path(__file__).resolve().parents[1]


def validate_revision(revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("A full Git commit SHA is required")
    if os.environ.get("GITHUB_ACTIONS") == "true" and (
        os.environ.get("GITHUB_EVENT_NAME") != "push"
        or os.environ.get("GITHUB_REF") != "refs/heads/sprint/1"
        or os.environ.get("GITHUB_REPOSITORY") != "Nathan0820/ThreadNest"
        or os.environ.get("GITHUB_SHA") != revision
    ):
        raise ValueError("Only the matching sprint/1 push may deploy the frontend")


def frontend_only(config):
    return (
        config.get("name") == APP
        and "backend" not in config
        and all(
            "backend" not in environment
            for environment in config.get("env", {}).values()
        )
    )


def package(build, destination, revision):
    validate_revision(revision)
    if platform.system() != "Linux" or platform.machine() not in {"x86_64", "AMD64"}:
        raise ValueError("Hosting artifacts must be packaged on Linux amd64, as in CI")
    build = build.resolve()
    if not (build / "deployment-manifest.json").is_file():
        raise ValueError("Run the Amplify adapter build before packaging")
    config = ROOT / "frontend" / "amplify.jsonc"
    settings = json.loads(config.read_text())
    if not frontend_only(settings):
        raise ValueError("Only the frontend-only app configuration may be packaged")
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(build.rglob("*")):
            if path.is_symlink() or not path.resolve().is_relative_to(build):
                raise ValueError(
                    "Hosting artifacts must not contain symlinks or external files"
                )
            if path.is_file():
                if path.name.startswith(".env"):
                    raise ValueError("Environment files must never be published")
                archive.write(path, path.relative_to(build).as_posix())
        archive.write(config, "amplify.jsonc")
        archive.writestr(
            "threadnest-release.json",
            json.dumps({"revision": revision, "platform": "linux-amd64"}),
        )
    validate_archive(destination, revision)
    print("Packaged tested frontend artifact: " + str(destination), flush=True)


def validate_archive(path, revision):
    with ZipFile(path) as archive:
        for name in archive.namelist():
            parts = PurePosixPath(name).parts
            if (
                name.startswith("/")
                or ".." in parts
                or "\\" in name
                or any(p.startswith(".env") for p in parts)
            ):
                raise ValueError(
                    "Unsafe or environment-bearing path in hosting artifact"
                )
        metadata = json.loads(archive.read("threadnest-release.json"))
        if metadata != {"revision": revision, "platform": "linux-amd64"}:
            raise ValueError(
                "Frontend artifact does not match the tested release revision/platform"
            )
        config = json.loads(archive.read("amplify.jsonc"))
        if not frontend_only(config):
            raise ValueError("The artifact must not provision an Amplify backend")
        if json.loads(archive.read("deployment-manifest.json")).get("version") != 1:
            raise ValueError("Unsupported hosting manifest")


def checked_origin(value):
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".amplify.app")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Unexpected Amplify HTTPS origin")
    return value.rstrip("/")


class FrontendRelease:
    def __init__(self, session, account, sleep=time.sleep):
        self.account, self.sleep = account, sleep
        config = Config(
            retries={"mode": "standard", "max_attempts": 5},
            connect_timeout=10,
            read_timeout=30,
        )
        self.sts = session.client("sts", region_name=REGION, config=config)
        self.amplify = session.client("amplifygen3", region_name=REGION, config=config)
        self.cf = session.client(
            "cloudformation", region_name="ap-southeast-1", config=config
        )

    def origin(self):
        aliases = self.amplify.list_aliases(AppName=APP, EnvironmentName=ENVIRONMENT)[
            "Aliases"
        ]
        candidates = [alias for alias in aliases if alias["Type"] == "ENVIRONMENT"]
        if not candidates:
            return None
        if len(candidates) != 1:
            raise ValueError("Expected one stable preview alias")
        return checked_origin(candidates[0]["Url"])

    def configure(self, revision):
        if self.sts.get_caller_identity()["Account"] != self.account:
            raise ValueError("AWS account mismatch")
        app = self.amplify.get_app(AppName=APP)
        if app.get("Backend"):
            raise ValueError("Frontend deployment must not modify an Amplify backend")
        environment = self.amplify.get_environment(
            AppName=APP, EnvironmentName=ENVIRONMENT
        )
        if environment.get("EnvironmentRolePermissionMode") != "SCOPED":
            raise ValueError("Expected a scoped frontend execution role")
        if (
            environment.get("SourceConfig", {})
            .get("GitSource", {})
            .get("DeploymentTriggerEvents")
        ):
            raise ValueError("Native Git deploys must not bypass the CI gate")
        stack = self.cf.describe_stacks(StackName="threadnest-demo-service")["Stacks"][
            0
        ]
        backend = next(
            item["OutputValue"]
            for item in stack["Outputs"]
            if item["OutputKey"] == "Endpoint"
        )
        if not re.fullmatch(
            r"https://[a-z0-9-]+\.ecs\.ap-southeast-1\.on\.aws", backend
        ):
            raise ValueError("Unexpected backend endpoint")
        origin = self.origin()
        variables = {
            "API_BASE_URL": backend,
            "NODE_ENV": "production",
            "RELEASE_REVISION": revision,
        }
        if origin:
            variables["APP_ORIGIN"] = origin
        self.variables(variables)
        return origin

    def variables(self, values):
        self.amplify.put_environment_variables(
            AppName=APP,
            EnvironmentName=ENVIRONMENT,
            EnvironmentVariables=[
                {"Key": key, "Value": value, "Type": "PLAINTEXT", "Scope": "ALL"}
                for key, value in values.items()
            ],
        )

    def upload(self, path):
        data = path.read_bytes()
        checksum = base64.b64encode(hashlib.sha256(data).digest()).decode()
        upload = self.amplify.create_source_upload(ZipUpload={"Digest": checksum})
        url = upload["ZipUpload"]["UploadUrl"]
        if urlparse(url).scheme != "https":
            raise ValueError("Artifact upload must use HTTPS")
        request = Request(
            url,
            data=data,
            method="PUT",
            headers={
                "Content-Type": "application/zip",
                "x-amz-checksum-sha256": checksum,
            },
        )
        with urlopen(request, timeout=180) as response:
            if response.status not in {200, 201, 204}:
                raise RuntimeError("Frontend artifact upload failed")
        return upload["SourceUploadId"]

    def deploy(self, source, revision):
        result = self.amplify.create_deployment(
            AppName=APP,
            EnvironmentName=ENVIRONMENT,
            SourceConfig={
                "ManualUploadSource": {
                    "SourceUploadId": source,
                    "SourceType": "PREBUILT_ARTIFACT",
                }
            },
            Description="Tested sprint/1 revision " + revision,
            Tags={"Project": "Threadnest", "Revision": revision},
        )
        deployment_id = result["DeploymentId"]
        print("Frontend deployment: " + deployment_id, flush=True)
        for _ in range(90):
            current = self.amplify.get_deployment(
                AppName=APP, EnvironmentName=ENVIRONMENT, DeploymentId=deployment_id
            )
            if current["Status"] == "SUCCEEDED":
                return current
            if current["Status"] in {"FAILED", "CANCELLED", "EXPIRED"}:
                raise RuntimeError(
                    "Frontend deployment "
                    + deployment_id
                    + " failed; inspect Amplify logs"
                )
            self.sleep(10)
        raise TimeoutError(
            "Frontend deployment still pending; inspect its status before retrying: "
            + deployment_id
        )

    def release(self, artifact, revision):
        validate_archive(artifact, revision)
        origin = self.configure(revision)
        upload = self.upload(artifact)
        result = self.deploy(upload, revision)
        if not origin:
            # The first successful deployment creates the stable alias. Apply its actual URL,
            # then redeploy the same tested artifact so HTTPS mutation checks are pinned.
            for _ in range(12):
                origin = self.origin()
                if origin:
                    break
                self.sleep(5)
            else:
                raise RuntimeError("No stable environment URL was returned by Amplify")
            self.variables({"APP_ORIGIN": origin})
            result = self.deploy(upload, revision)
        variables = {
            item["Key"]: item.get("Value")
            for item in result.get("EnvironmentVariables", [])
        }
        if (
            variables.get("APP_ORIGIN") != origin
            or variables.get("RELEASE_REVISION") != revision
        ):
            raise RuntimeError(
                "The deployed origin/revision configuration does not match the release"
            )
        for _ in range(12):
            try:
                with urlopen(origin + "/api/health", timeout=15) as response:
                    health = json.load(response)
                if health == {"status": "ok", "revision": revision}:
                    break
            except (OSError, ValueError):
                pass
            self.sleep(5)
        else:
            raise RuntimeError(
                "Frontend revision or upstream readiness verification failed"
            )
        for requested_origin, expected_status in [
            (origin, 422),
            ("https://attacker.invalid", 403),
        ]:
            request = Request(
                origin + "/api/auth/register",
                data=b"{}",
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Origin": requested_origin,
                },
            )
            try:
                with urlopen(request, timeout=15) as response:
                    status = response.status
            except HTTPError as error:
                status = error.code
            if status != expected_status:
                raise RuntimeError("Hosted registration origin validation failed")
        output = os.environ.get("GITHUB_OUTPUT")
        if output:
            with Path(output).open("a") as handle:
                handle.write("url=" + origin + "\n")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a") as handle:
                handle.write(
                    f"## Frontend release\n\n- Commit: `{revision}`\n- Deployment: `{result['DeploymentId']}`\n- Website: {origin}\n- Region: Tokyo\n- Result: frontend revision and backend readiness passed\n"
                )
        print(
            json.dumps(
                {
                    "revision": revision,
                    "deployment": result["DeploymentId"],
                    "url": origin,
                }
            ),
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--account-id")
    parser.add_argument("--profile")
    parser.add_argument(
        "--prepare", type=Path, help="Package this adapter output rather than deploying"
    )
    args = parser.parse_args()
    validate_revision(args.revision)
    if args.prepare:
        package(args.prepare, args.artifact, args.revision)
        return
    if not args.account_id:
        parser.error("--account-id is required to deploy")
    session = boto3.Session(profile_name=args.profile)
    FrontendRelease(session, args.account_id).release(args.artifact, args.revision)


if __name__ == "__main__":
    main()

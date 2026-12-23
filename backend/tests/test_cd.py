"""Release safety tests: external AWS/Docker boundaries are replaced, no live resources."""

import contextlib
import importlib.util
import io
import json
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "release_aws", ROOT / "scripts" / "release_aws.py"
)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)


setup_spec = importlib.util.spec_from_file_location(
    "configure_cd", ROOT / "scripts" / "configure_cd.py"
)
setup = importlib.util.module_from_spec(setup_spec)
setup_spec.loader.exec_module(setup)


class Template(yaml.SafeLoader):
    """Reads CloudFormation YAML; !Sub, !Ref and the like keep only their value."""


def tag_value(loader, _suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return node.value
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


Template.add_multi_constructor("!", tag_value)


def resources(name):
    text = (ROOT / "infra" / "aws" / name).read_text()
    return yaml.load(text, Template)["Resources"]


class ReleaseSafetyTests(unittest.TestCase):
    def setUp(self):
        self.revision = "a" * 40
        self.foundation = {
            "ClusterArn": "cluster",
            "RepositoryUri": "712723095486.dkr.ecr.ap-southeast-1.amazonaws.com/test",
        }
        self.server = {
            "Endpoint": "https://203.0.113.7",
            "ApiTaskArn": "base-api",
            "ApiTaskRoleArn": "photo-role",
            "MigrationTaskArn": "base-migration",
        }
        self.service = {
            "StackName": "threadnest-demo-server-api",
            "StackStatus": "UPDATE_COMPLETE",
            "Parameters": [
                {"ParameterKey": "ApiTaskArn", "ParameterValue": "old-api"},
                {"ParameterKey": "FoundationStack", "ParameterValue": "foundation"},
            ],
        }
        self.release = cd.Release(Mock(), "712723095486", sleep=lambda _: None)

    def test_github_rejects_pr_wrong_branch_repo_or_revision(self):
        environment = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REF": cd.BRANCH,
            "GITHUB_REPOSITORY": cd.REPOSITORY,
            "GITHUB_SHA": self.revision,
        }
        cd.verify_context(self.revision, environment)
        for key, value in [
            ("GITHUB_EVENT_NAME", "pull_request"),
            ("GITHUB_REF", "refs/heads/main"),
            ("GITHUB_REPOSITORY", "attacker/ThreadNest"),
            ("GITHUB_SHA", "b" * 40),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                cd.verify_context(self.revision, {**environment, key: value})
        with self.assertRaises(ValueError):
            cd.verify_context("not-a-sha", {})

    def test_definition_preserves_secrets_and_security_without_mutating_baseline(self):
        baseline = {
            "taskDefinitionArn": "old:1",
            "revision": 1,
            "executionRoleArn": "execution-role",
            "containerDefinitions": [
                {
                    "name": "Main",
                    "image": "old-image",
                    "readonlyRootFilesystem": True,
                    "secrets": [{"name": "PGPASSWORD", "valueFrom": "secret-arn"}],
                }
            ],
        }
        result = cd.release_definition(
            baseline,
            "repo@sha256:" + "b" * 64,
            "threadnest-demo-cd-migrate",
            self.revision,
        )
        self.assertEqual(
            result["containerDefinitions"][0]["secrets"],
            baseline["containerDefinitions"][0]["secrets"],
        )
        self.assertEqual(
            result["containerDefinitions"][0]["image"], "repo@sha256:" + "b" * 64
        )
        self.assertEqual(result["family"], "threadnest-demo-cd-migrate")
        self.assertNotIn("revision", result)
        self.assertNotIn("taskDefinitionArn", result)
        self.assertEqual(baseline["containerDefinitions"][0]["image"], "old-image")
        # (role on the baseline, role this task kind may have)
        for actual, expected in [
            ("photo-role", None),
            ("other-role", "photo-role"),
            (None, "photo-role"),
        ]:
            with self.subTest(actual=actual), self.assertRaises(ValueError):
                cd.release_definition(
                    {**baseline, "taskRoleArn": actual},
                    "new",
                    "family",
                    self.revision,
                    expected,
                )
        allowed = cd.release_definition(
            {**baseline, "taskRoleArn": "photo-role"},
            "new",
            "family",
            self.revision,
            "photo-role",
        )
        self.assertEqual(allowed["taskRoleArn"], "photo-role")

    def test_only_the_exact_policies_pass_the_role_check(self):
        foundation = {"MediaBucketArn": "arn:aws:s3:::media"}
        server = {
            "ApiTaskRoleArn": "arn:aws:iam::712723095486:role/api-role",
            "MailFrom": "hi@example.com",
        }
        iam = self.release.iam

        def role(documents, attached=()):
            iam.list_role_policies.return_value = {"PolicyNames": list(documents)}
            iam.list_attached_role_policies.return_value = {
                "AttachedPolicies": list(attached)
            }
            iam.get_role_policy.side_effect = lambda RoleName, PolicyName: {
                "PolicyDocument": documents[PolicyName]
            }

        def policies(**changes):
            values = {
                "bucket_arn": "arn:aws:s3:::media",
                "account": "712723095486",
                "sender": "hi@example.com",
            }
            return cd.api_policies(**{**values, **changes})

        def changed(name, **fields):
            documents = policies()
            documents[name]["Statement"][0].update(fields)
            return documents

        good = policies()
        role(good)
        self.release.check_task_role(foundation, server)
        for name, arguments in {
            "whole bucket": (changed("PostPhotos", Resource="arn:aws:s3:::media/*"),),
            "other bucket": (policies(bucket_arn="arn:aws:s3:::other"),),
            "listing": (changed("PostPhotos", Action=["s3:ListBucket"]),),
            "any sender": (changed("SendEmail", Condition={}),),
            "other sender": (policies(sender="someone@example.com"),),
            "all of SES": (changed("SendEmail", Action=["ses:*"]),),
            "no email": ({"PostPhotos": good["PostPhotos"]},),
            "third inline policy": ({**good, "More": good["PostPhotos"]},),
            "managed policy": (good, [{"PolicyName": "Admin"}]),
        }.items():
            role(*arguments)
            with self.subTest(name), self.assertRaisesRegex(ValueError, "exactly"):
                self.release.check_task_role(foundation, server)
        role(good)
        for missing in [
            ({}, server),
            (foundation, {}),
            (foundation, {**server, "MailFrom": ""}),
        ]:
            with self.assertRaisesRegex(ValueError, "Update the foundation"):
                self.release.check_task_role(*missing)

    def test_template_role_matches_the_policies_the_release_expects(self):
        inline = resources("server.yaml")["ApiTaskRole"]["Properties"]["Policies"]
        documents = {item["PolicyName"]: item["PolicyDocument"] for item in inline}
        photos = documents["PostPhotos"]["Statement"][0]
        photos["Resource"] = photos["Resource"][0].replace("${BucketArn}", "arn")
        email = documents["SendEmail"]["Statement"][0]
        for name, value in {
            "Partition": "aws",
            "Region": cd.REGION,
            "AccountId": "712723095486",
        }.items():
            email["Resource"] = email["Resource"].replace("${AWS::" + name + "}", value)
        self.assertEqual(documents, cd.api_policies("arn", "712723095486", "MailFrom"))

    def test_account_mismatch_blocks_all_stack_reads_and_mutations(self):
        self.release.sts.get_caller_identity.return_value = {"Account": "wrong"}
        with self.assertRaises(ValueError):
            self.release.prepare()
        self.release.cf.describe_stacks.assert_not_called()
        self.release.ecr.get_authorization_token.assert_not_called()

    def test_failed_migration_blocks_the_service_update(self):
        self.release.register = Mock(side_effect=["new-api", "new-migration"])
        self.release.ecs.run_task.return_value = {"tasks": [{"taskArn": "task"}]}
        self.release.ecs.describe_tasks.return_value = {
            "tasks": [{"lastStatus": "STOPPED", "containers": [{"exitCode": 1}]}]
        }
        self.release.update_service = Mock()
        with (
            patch.dict(cd.os.environ, {"GITHUB_STEP_SUMMARY": ""}),
            self.assertRaisesRegex(RuntimeError, "Migration failed"),
        ):
            self.release.deploy(
                (self.foundation, self.server, self.service),
                "image",
                self.revision,
            )
        self.release.update_service.assert_not_called()
        self.release.ecs.stop_task.assert_not_called()
        self.release.ecs.run_task.assert_called_once_with(
            cluster="cluster",
            taskDefinition="new-migration",
            launchType="EC2",
            startedBy="threadnest-cd",
        )
        api, migration = self.release.register.call_args_list
        self.assertEqual(api.args[-1], "photo-role")
        self.assertNotIn("photo-role", migration.args)

    def test_timeout_stops_only_the_started_migration_and_blocks_service(self):
        self.release.ecs.run_task.return_value = {
            "tasks": [{"taskArn": "migration-task"}]
        }
        self.release.ecs.describe_tasks.return_value = {
            "tasks": [{"lastStatus": "RUNNING"}]
        }
        with self.assertRaises(TimeoutError):
            self.release.migrate(self.foundation, "migration-definition")
        self.release.ecs.stop_task.assert_called_once_with(
            cluster="cluster",
            task="migration-task",
            reason="CD migration interrupted or timed out",
        )
        self.release.cf.update_stack.assert_not_called()

    def test_image_revision_mismatch_blocks_registry_login_and_push(self):
        image = '[{"Os":"linux","Architecture":"arm64","Config":{"Labels":{"org.opencontainers.image.revision":"wrong"}}}]'
        with (
            patch.object(cd.subprocess, "check_output", return_value=image),
            self.assertRaisesRegex(ValueError, "revision label"),
        ):
            self.release.publish(
                "image", self.foundation["RepositoryUri"], self.revision
            )
        self.release.ecr.get_authorization_token.assert_not_called()

    def test_only_an_arm_image_can_be_released(self):
        labels = {"org.opencontainers.image.revision": self.revision}
        for system, architecture in [("linux", "amd64"), ("windows", "arm64")]:
            image = [
                {
                    "Os": system,
                    "Architecture": architecture,
                    "Config": {"Labels": labels},
                }
            ]
            with (
                self.subTest(architecture),
                patch.object(
                    cd.subprocess, "check_output", return_value=json.dumps(image)
                ),
                self.assertRaisesRegex(ValueError, "arm64"),
            ):
                self.release.publish(
                    "image", self.foundation["RepositoryUri"], self.revision
                )
        self.release.ecr.get_authorization_token.assert_not_called()

    def test_a_full_server_blocks_the_release_before_the_service_update(self):
        self.release.ecs.run_task.return_value = {
            "tasks": [],
            "failures": [{"reason": "RESOURCE:MEMORY"}],
        }
        self.release.register = Mock(side_effect=["new-api", "new-migration"])
        with (
            patch.dict(cd.os.environ, {"GITHUB_STEP_SUMMARY": ""}),
            self.assertRaisesRegex(RuntimeError, "could not start"),
        ):
            self.release.deploy(
                (self.foundation, self.server, self.service), "image", self.revision
            )
        self.release.cf.update_stack.assert_not_called()

    def test_prepare_reads_the_server_stacks_and_refuses_another_address(self):
        self.release.sts.get_caller_identity.return_value = {"Account": "712723095486"}
        self.release.check_task_role = Mock()

        def outputs(values):
            return [{"OutputKey": k, "OutputValue": v} for k, v in values.items()]

        stacks = {
            "threadnest-demo-foundation": {"Outputs": outputs(self.foundation)},
            "threadnest-demo-server": {"Outputs": outputs(self.server)},
            "threadnest-demo-server-api": self.service,
        }
        self.release.cf.describe_stacks.side_effect = lambda StackName: {
            "Stacks": [stacks[StackName]]
        }
        self.assertEqual(
            self.release.prepare(), (self.foundation, self.server, self.service)
        )
        for address in ["http://203.0.113.7", "https://203.0.113.7.attacker.invalid"]:
            stacks["threadnest-demo-server"]["Outputs"] = outputs(
                {**self.server, "Endpoint": address}
            )
            with self.subTest(address), self.assertRaisesRegex(ValueError, "address"):
                self.release.prepare()

    def test_service_update_reuses_template_and_preserves_other_parameters(self):
        updated = {
            **self.service,
            "Parameters": [{"ParameterKey": "ApiTaskArn", "ParameterValue": "new-api"}],
            "Outputs": [
                {
                    "OutputKey": "ServiceArn",
                    "OutputValue": "arn:aws:ecs:ap-southeast-1:712723095486:service/demo/api",
                }
            ],
        }
        self.release.ecs.describe_services.return_value = {
            "services": [
                {
                    "deployments": [
                        {
                            "status": "PRIMARY",
                            "taskDefinition": "new-api",
                            "rolloutState": "COMPLETED",
                            "runningCount": 1,
                        }
                    ]
                }
            ]
        }
        self.release.cf.describe_stacks.return_value = {"Stacks": [updated]}
        self.release.update_service(self.service, "new-api")
        self.release.cf.update_stack.assert_called_once_with(
            StackName="threadnest-demo-server-api",
            UsePreviousTemplate=True,
            Parameters=[
                {"ParameterKey": "ApiTaskArn", "ParameterValue": "new-api"},
                {"ParameterKey": "FoundationStack", "UsePreviousValue": True},
            ],
        )

    def test_rollout_waits_for_ecs_after_stack_completion(self):
        self.release.sleep = Mock()
        describe = self.release.ecs.describe_services

        def snapshot(state, running):
            return {
                "services": [
                    {
                        "deployments": [
                            {
                                "status": "PRIMARY",
                                "taskDefinition": "new-api",
                                "rolloutState": state,
                                "runningCount": running,
                            }
                        ]
                    }
                ]
            }

        describe.side_effect = [
            snapshot("IN_PROGRESS", 1),
            snapshot("COMPLETED", 0),
            snapshot("COMPLETED", 1),
        ]
        self.release.wait_for_rollout("cluster", "service", "new-api")
        self.assertEqual(describe.call_count, 3)
        self.assertEqual(self.release.sleep.call_count, 2)

        describe.side_effect = None
        describe.return_value = snapshot("IN_PROGRESS", 1)
        describe.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "IN_PROGRESS"):
            self.release.wait_for_rollout("cluster", "service", "new-api")
        self.assertEqual(describe.call_count, 13)

        for response in (snapshot("FAILED", 1), {"failures": [{"reason": "MISSING"}]}):
            describe.return_value = response
            self.release.sleep.reset_mock()
            with self.assertRaises(RuntimeError):
                self.release.wait_for_rollout("cluster", "service", "new-api")
            self.release.sleep.assert_not_called()

    def test_service_rollback_cannot_pass_as_a_new_release(self):
        updated = {
            **self.service,
            "Parameters": [{"ParameterKey": "ApiTaskArn", "ParameterValue": "new-api"}],
            "Outputs": [
                {
                    "OutputKey": "ServiceArn",
                    "OutputValue": "arn:aws:ecs:ap-southeast-1:712723095486:service/demo/api",
                },
            ],
        }
        self.release.cf.describe_stacks.return_value = {"Stacks": [updated]}
        self.release.ecs.describe_services.return_value = {
            "services": [
                {
                    "deployments": [
                        {
                            "status": "PRIMARY",
                            "taskDefinition": "old-api",
                            "rolloutState": "COMPLETED",
                            "runningCount": 1,
                        }
                    ]
                }
            ]
        }
        with self.assertRaisesRegex(RuntimeError, "expected completed release"):
            self.release.update_service(self.service, "new-api")

    def test_policy_preflight_requires_cloudformation_read_and_update_actions(self):
        schema = {
            "handlers": {
                "read": {"permissions": ["ecs:DescribeServiceRevisions"]},
                "update": {"permissions": ["ecs:ListServiceDeployments"]},
            }
        }
        policy = {
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": [
                        "ecs:ListServiceDeployments",
                        "ecs:DescribeServiceRevisions",
                    ],
                }
            ]
        }
        setup.require_provider_actions(policy, schema)
        policy["Statement"][0]["Action"].remove("ecs:ListServiceDeployments")
        with self.assertRaisesRegex(ValueError, "ecs:ListServiceDeployments"):
            setup.require_provider_actions(policy, schema)

    def test_policy_preflight_does_not_count_denied_provider_actions(self):
        schema = {
            "handlers": {
                "read": {"permissions": []},
                "update": {"permissions": ["ecs:ListServiceDeployments"]},
            }
        }
        policy = {
            "Statement": [{"Effect": "Deny", "Action": "ecs:ListServiceDeployments"}]
        }
        with self.assertRaisesRegex(ValueError, "ecs:ListServiceDeployments"):
            setup.require_provider_actions(policy, schema)


class ProbeTests(unittest.TestCase):
    """The monitoring probe reads the certificate without letting it hide the site check."""

    def run_probe(self, connect):
        code = resources("monitoring.yaml")["Probe"]["Properties"]["Code"]["ZipFile"]
        probe = {}
        exec(code, probe)  # noqa: S102 - our own template
        site = MagicMock(status=200, url="https://site.invalid/api/health")
        site.__enter__.return_value = site
        site.read.return_value = b'{"status": "ok", "revision": "abc"}'
        context = MagicMock()
        tls = context.wrap_socket.return_value.__enter__.return_value
        tls.getpeercert.return_value = {
            "notAfter": time.strftime(
                "%b %d %H:%M:%S %Y GMT", time.gmtime(time.time() + 50.5 * 3600)
            )
        }
        output = io.StringIO()
        with (
            patch.dict(
                "os.environ",
                {"ORIGIN": "https://site.invalid", "SERVER": "203.0.113.7"},
            ),
            patch("socket.create_connection", connect),
            patch("ssl.create_default_context", return_value=context),
            patch("urllib.request.urlopen", return_value=site),
            contextlib.redirect_stdout(output),
        ):
            result = probe["handler"]({}, None)
        return result, output.getvalue()

    def test_probe_logs_the_hours_left(self):
        self.assertEqual(self.run_probe(MagicMock()), ("abc", "certificate 50\n"))

    def test_unreadable_certificate_leaves_the_site_check_running(self):
        result, output = self.run_probe(Mock(side_effect=TimeoutError))
        self.assertEqual(result, "abc")
        # Three words, so the two-word metric filter doesn't count it as a reading.
        self.assertEqual(output, "certificate unreadable: TimeoutError\n")

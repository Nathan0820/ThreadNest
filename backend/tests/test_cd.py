"""Release safety tests: external AWS/Docker boundaries are replaced, no live resources."""

import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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


class ReleaseSafetyTests(unittest.TestCase):
    def setUp(self):
        self.revision = "a" * 40
        self.foundation = {
            "ClusterArn": "cluster",
            "PublicSubnets": "subnet-one,subnet-two",
            "TaskSecurityGroup": "group",
            "RepositoryUri": "712723095486.dkr.ecr.ap-southeast-1.amazonaws.com/test",
        }
        self.service = {
            "StackName": "threadnest-demo-service",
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

    def test_only_the_exact_photo_policy_passes_the_role_check(self):
        foundation = {"MediaBucketArn": "arn:aws:s3:::media"}
        tasks = {"ApiTaskRoleArn": "arn:aws:iam::712723095486:role/photo-role"}
        iam = self.release.iam

        def role(document, inline=("PostPhotos",), attached=()):
            iam.list_role_policies.return_value = {"PolicyNames": list(inline)}
            iam.list_attached_role_policies.return_value = {
                "AttachedPolicies": list(attached)
            }
            iam.get_role_policy.return_value = {"PolicyDocument": document}

        policy = cd.photo_policy("arn:aws:s3:::media")
        role(policy)
        self.release.check_task_role(foundation, tasks)
        iam.get_role_policy.assert_called_with(
            RoleName="photo-role", PolicyName="PostPhotos"
        )

        def changed(**fields):
            return {**policy, "Statement": [{**policy["Statement"][0], **fields}]}

        for name, arguments in {
            "whole bucket": (changed(Resource="arn:aws:s3:::media/*"),),
            "other bucket": (cd.photo_policy("arn:aws:s3:::other"),),
            "listing": (changed(Action=["s3:GetObject", "s3:ListBucket"]),),
            "wildcard": (changed(Action="s3:*"),),
            "second statement": (
                {**policy, "Statement": policy["Statement"] * 2},
            ),
            "second inline policy": (policy, ["PostPhotos", "More"]),
            "managed policy": (policy, ["PostPhotos"], [{"PolicyName": "Admin"}]),
        }.items():
            with self.subTest(name), self.assertRaises(ValueError):
                role(*arguments)
                self.release.check_task_role(foundation, tasks)
        role(policy)
        for missing in [({}, tasks), (foundation, {})]:
            with self.assertRaisesRegex(ValueError, "Create the photo bucket"):
                self.release.check_task_role(*missing)

    def test_template_role_matches_the_policy_the_release_expects(self):
        template = json.loads((ROOT / "infra" / "aws" / "tasks.json").read_text())
        (inline,) = template["Resources"]["ApiTaskRole"]["Properties"]["Policies"]
        self.assertEqual(inline["PolicyName"], "PostPhotos")
        document = inline["PolicyDocument"]
        resource = document["Statement"][0]["Resource"]["Fn::Sub"][0]
        document["Statement"][0]["Resource"] = resource.replace("${BucketArn}", "arn")
        self.assertEqual(document, cd.photo_policy("arn"))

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
                (
                    self.foundation,
                    {
                        "ApiTaskArn": "base-api",
                        "ApiTaskRoleArn": "photo-role",
                        "MigrationTaskArn": "base-migration",
                    },
                    self.service,
                ),
                "image",
                self.revision,
            )
        self.release.update_service.assert_not_called()
        self.release.ecs.stop_task.assert_not_called()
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
        image = '[{"Os":"linux","Architecture":"amd64","Config":{"Labels":{"org.opencontainers.image.revision":"wrong"}}}]'
        with (
            patch.object(cd.subprocess, "check_output", return_value=image),
            self.assertRaisesRegex(ValueError, "revision label"),
        ):
            self.release.publish(
                "image", self.foundation["RepositoryUri"], self.revision
            )
        self.release.ecr.get_authorization_token.assert_not_called()

    def test_service_update_reuses_template_and_preserves_other_parameters(self):
        updated = {
            **self.service,
            "Parameters": [{"ParameterKey": "ApiTaskArn", "ParameterValue": "new-api"}],
            "Outputs": [
                {
                    "OutputKey": "Endpoint",
                    "OutputValue": "https://demo.ecs.ap-southeast-1.on.aws",
                }
            ],
        }
        updated["Outputs"].append(
            {
                "OutputKey": "ServiceArn",
                "OutputValue": "arn:aws:ecs:ap-southeast-1:712723095486:service/demo/api",
            }
        )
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
        endpoint = self.release.update_service(self.service, "new-api")
        self.assertEqual(endpoint, "https://demo.ecs.ap-southeast-1.on.aws")
        self.release.cf.update_stack.assert_called_once_with(
            StackName="threadnest-demo-service",
            UsePreviousTemplate=True,
            Capabilities=["CAPABILITY_IAM"],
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
                {
                    "OutputKey": "Endpoint",
                    "OutputValue": "https://demo.ecs.ap-southeast-1.on.aws",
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

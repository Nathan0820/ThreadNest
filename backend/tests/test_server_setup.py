"""Restoring onto the server: the API must stay off unless the data matches the copy."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "deploy_aws", ROOT / "scripts" / "deploy_aws.py"
)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)

DUMP = "move-20261222T190000Z.dump"
OUTPUTS = {
    "BackupBucketName": "backups",
    "BootstrapTaskArn": "bootstrap",
    "MigrationTaskArn": "migration",
}


class RestoreTests(unittest.TestCase):
    def setUp(self):
        copies = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(deploy, "COPIES", copies))
        self.saved = copies / (DUMP + ".rows")
        self.saved.write_text("rows posts 2:abc\nrows users 1:def\n")
        self.setup = deploy.Setup("profile", sleep=lambda _: None)
        self.steps = Mock()
        self.setup.outputs = Mock(return_value=OUTPUTS)
        self.setup.exists = Mock(return_value=True)
        self.setup.aws = Mock(return_value="https://link.invalid")
        self.setup.scale = self.steps.scale
        self.setup.job = self.steps.job
        self.setup.shell = self.steps.shell

    def order(self):
        return [
            call.args[0] if call[0] != "shell" else "shell"
            for call in self.steps.mock_calls
        ]

    def test_matching_data_is_migrated_before_the_api_starts(self):
        self.steps.shell.return_value = "rows users 1:def\nrows posts 2:abc\n"
        self.setup.restore(DUMP)
        self.assertEqual(
            self.order(), [0, "shell", "bootstrap", "shell", "migration", 1]
        )

    def test_different_data_keeps_the_api_off(self):
        self.steps.shell.return_value = "rows users 1:def\nrows posts 1:abc\n"
        with self.assertRaisesRegex(RuntimeError, "differs"):
            self.setup.restore(DUMP)
        self.assertEqual(self.order(), [0, "shell", "bootstrap", "shell"])

    def test_nothing_changes_without_a_fingerprint_or_with_an_unsafe_name(self):
        self.saved.unlink()
        for name in [DUMP, "x.dump'; reboot; '", "../x.dump"]:
            with self.subTest(name), self.assertRaises(ValueError):
                self.setup.restore(name)
        self.assertEqual(self.steps.mock_calls, [])

    def test_a_previewed_stack_does_not_count_as_existing(self):
        setup = deploy.Setup("profile")
        for status, expected in [
            ("REVIEW_IN_PROGRESS", False),
            ("CREATE_COMPLETE", True),
        ]:
            stack = {"StackName": "threadnest-demo-server", "StackStatus": status}
            setup.aws = Mock(return_value={"Stacks": [stack]})
            with self.subTest(status):
                self.assertEqual(setup.exists("server"), expected)

    def test_both_sides_of_the_move_use_the_same_fingerprint(self):
        template = (ROOT / "infra" / "aws" / "move.yaml").read_text()
        self.assertIn(deploy.FINGERPRINT, template)

"""Which changes may skip the checks."""

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("release_needed", ROOT / "scripts/release_needed.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseNeededTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.git("init", "-q", "-b", "main")
        self.base = self.commit({"app.py": "1\n2\n3\n", "README.md": "a"})

    def git(self, *command):
        return subprocess.run(
            ("git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false", *command),
            check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD")

    def changed(self):
        return release.code_changed(self.base, self.git("rev-parse", "HEAD"), self.repo)

    def merge_branch(self, files):
        self.git("switch", "-qc", "feature")
        self.commit(files)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "feature")

    def test_documents_alone_do_not_need_a_release(self):
        self.merge_branch({"README.md": "b", "infra/aws/guide.md": "x", "docs/design/screen é.png": "x"})
        self.assertFalse(self.changed())

    def test_merged_code_needs_the_checks(self):
        self.merge_branch({"app.py": "2", "README.md": "b"})
        self.assertTrue(self.changed())

    def test_code_waiting_behind_a_documents_commit_needs_the_checks(self):
        self.commit({"app.py": "2"})
        self.commit({"README.md": "b"})
        self.assertTrue(self.changed())

    def test_reverted_code_needs_the_checks(self):
        self.commit({"app.py": "2"})
        self.commit({"app.py": "1\n2\n3\n"})
        self.assertTrue(self.changed())

    def test_code_renamed_to_a_document_needs_the_checks(self):
        self.git("mv", "app.py", "app.md")
        self.commit({})
        self.assertTrue(self.changed())

    def needed(self, event="pull_request", attempt="1"):
        with patch.dict(os.environ, {"GITHUB_EVENT_NAME": event, "GITHUB_RUN_ATTEMPT": attempt}):
            return release.needed()

    def test_doubt_means_everything_runs(self):
        for error in (OSError, subprocess.CalledProcessError(1, "git")):
            with self.subTest(error), patch.object(release, "code_changed", side_effect=error):
                self.assertTrue(self.needed())

    def test_only_a_first_pull_request_run_can_skip(self):
        with patch.object(release, "code_changed", return_value=False) as compare:
            self.assertFalse(self.needed())
            compare.assert_called_once_with("HEAD^1", "HEAD")
            self.assertTrue(self.needed(attempt="2"))
            self.assertTrue(self.needed("push"))
            self.assertTrue(self.needed("workflow_dispatch"))

    def test_a_pull_request_ignores_code_that_reached_its_base_meanwhile(self):
        self.git("switch", "-qc", "feature")
        self.commit({"README.md": "b"})
        self.git("switch", "-q", "main")
        self.commit({"app.py": "2"})
        self.git("merge", "-q", "--no-ff", "-m", "merge", "feature")
        self.assertFalse(release.code_changed("HEAD^1", "HEAD", self.repo))

"""Which changes may skip the checks and the deployment."""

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
        self.live = self.commit({"app.py": "1\n2\n3\n", "README.md": "a"})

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
        return release.code_changed(self.live, self.git("rev-parse", "HEAD"), self.repo)

    def merge_branch(self, files):
        self.git("switch", "-qc", "feature")
        self.commit(files)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "feature")

    def test_documents_alone_do_not_need_a_release(self):
        self.merge_branch({"README.md": "b", "infra/aws/guide.md": "x", "docs/design/screen é.png": "x"})
        self.assertFalse(self.changed())

    def test_merged_code_needs_a_release(self):
        self.merge_branch({"app.py": "2", "README.md": "b"})
        self.assertTrue(self.changed())

    def test_code_waiting_behind_a_documents_commit_needs_a_release(self):
        self.commit({"app.py": "2"})
        self.commit({"README.md": "b"})
        self.assertTrue(self.changed())

    def test_reverted_code_needs_a_release(self):
        self.commit({"app.py": "2"})
        self.commit({"app.py": "1\n2\n3\n"})
        self.assertTrue(self.changed())

    def test_code_renamed_to_a_document_needs_a_release(self):
        self.git("mv", "app.py", "app.md")
        self.commit({})
        self.assertTrue(self.changed())

    def test_last_release_is_the_newest_run_that_finished_its_last_step(self):
        def step(conclusion):
            return {"jobs": [{"steps": [{"name": release.LAST_STEP, "conclusion": conclusion}]}, {"name": "queued"}]}

        answers = {
            "workflows/ci.yml/runs?branch=sprint/10&event=push&per_page=30": {"workflow_runs": [
                {"id": 4, "head_sha": "now"}, {"id": 3, "head_sha": "failed"},
                {"id": 2, "head_sha": "live"}, {"id": 1, "head_sha": "old"}]},
            "runs/4/jobs": {"jobs": []}, "runs/3/jobs": step("failure"),
            "runs/2/jobs": step("success"), "runs/1/jobs": step("success"),
        }
        with patch.object(release, "github", answers.__getitem__):
            self.assertEqual(release.last_release("sprint/10"), "live")

    def needed(self, event="push", attempt="1"):
        with patch.dict(os.environ, {
            "GITHUB_EVENT_NAME": event, "GITHUB_RUN_ATTEMPT": attempt, "GITHUB_REF_NAME": "sprint/10",
        }):
            return release.needed()

    def test_doubt_means_everything_runs(self):
        for doubt in ({"return_value": None}, {"return_value": "0" * 40}, {"side_effect": OSError}):
            with self.subTest(doubt), patch.object(release, "last_release", **doubt):
                self.assertTrue(self.needed())

    def test_a_push_is_compared_with_the_last_release_and_a_pull_request_with_its_base(self):
        with patch.object(release, "last_release", return_value="live"), \
                patch.object(release, "code_changed", return_value=False) as compare:
            self.assertFalse(self.needed("push"))
            compare.assert_called_with("live", "HEAD")
            self.assertFalse(self.needed("pull_request"))
            compare.assert_called_with("HEAD^1", "HEAD")

    def test_reruns_and_manual_runs_never_skip(self):
        with patch.object(release, "last_release", return_value=self.live), \
                patch.object(release, "code_changed", return_value=False):
            self.assertTrue(self.needed("push", attempt="2"))
            self.assertTrue(self.needed("pull_request", attempt="2"))
            self.assertTrue(self.needed("workflow_dispatch"))

    def test_a_pull_request_ignores_code_that_reached_its_base_meanwhile(self):
        self.git("switch", "-qc", "feature")
        self.commit({"README.md": "b"})
        self.git("switch", "-q", "main")
        self.commit({"app.py": "2"})
        self.git("merge", "-q", "--no-ff", "-m", "merge", "feature")
        self.assertFalse(release.code_changed("HEAD^1", "HEAD", self.repo))

    def test_the_workflow_still_has_the_step_this_looks_for(self):
        self.assertIn(f"- name: {release.LAST_STEP}\n", (ROOT / ".github/workflows/ci.yml").read_text())

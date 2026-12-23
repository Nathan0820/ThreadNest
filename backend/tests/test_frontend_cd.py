"""Frontend artifact and release guards without publishing a live deployment."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "release_frontend", ROOT / "scripts/release_frontend.py"
)
frontend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frontend)


class FrontendReleaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.revision = "a" * 40
        # Packaging exercises a valid release; never inherit the runner's PR or push context.
        self.enterContext(
            patch.dict(
                frontend.os.environ,
                {
                    "GITHUB_ACTIONS": "true",
                    "GITHUB_EVENT_NAME": "push",
                    "GITHUB_REF": "refs/heads/sprint/10",
                    "GITHUB_REPOSITORY": "Nathan0820/ThreadNest",
                    "GITHUB_SHA": self.revision,
                },
            )
        )
        self.archive = self.directory / "web.zip"
        self.release = frontend.FrontendRelease(
            Mock(), "123456789012", sleep=lambda _: None
        )

    def artifact(self, revision=None, extra=None, backend=False):
        with ZipFile(self.archive, "w") as archive:
            archive.writestr(
                "threadnest-release.json",
                json.dumps(
                    {"revision": revision or self.revision, "platform": "linux-amd64"}
                ),
            )
            archive.writestr(
                "amplify.jsonc",
                json.dumps(
                    {"name": "threadnest", **({"backend": {}} if backend else {})}
                ),
            )
            archive.writestr("deployment-manifest.json", '{"version":1}')
            if extra:
                archive.writestr(extra, "must not publish")
        return self.archive

    def test_frontend_release_context_guards_reject_untrusted_events_and_commits(self):
        frontend.validate_revision(self.revision)
        for key, value in [
            ("GITHUB_EVENT_NAME", "pull_request"),
            ("GITHUB_REF", "refs/heads/main"),
            ("GITHUB_REPOSITORY", "attacker/ThreadNest"),
            ("GITHUB_SHA", "b" * 40),
        ]:
            with (
                self.subTest(key=key),
                patch.dict(frontend.os.environ, {key: value}),
                self.assertRaisesRegex(ValueError, "matching sprint/10 push"),
            ):
                frontend.validate_revision(self.revision)
        with self.assertRaisesRegex(ValueError, "full Git commit"):
            frontend.validate_revision("invalid-sha")

    def test_wrong_revision_is_rejected_before_aws_configuration(self):
        self.artifact(revision="b" * 40)
        self.release.configure = Mock()
        with self.assertRaisesRegex(ValueError, "revision/platform"):
            self.release.release(self.archive, self.revision)
        self.release.configure.assert_not_called()
        self.release.amplify.create_source_upload.assert_not_called()

    def test_private_paths_and_backend_provisioning_are_rejected(self):
        for name in [
            "../credentials",
            ".env.production",
            "compute/default/.env.local",
            "/absolute",
        ]:
            with self.subTest(path=name), self.assertRaises(ValueError):
                frontend.validate_archive(self.artifact(extra=name), self.revision)
        with self.assertRaisesRegex(ValueError, "Amplify backend"):
            frontend.validate_archive(self.artifact(backend=True), self.revision)

    def test_environment_level_backend_configuration_is_rejected(self):
        self.assertFalse(
            frontend.frontend_only(
                {"name": "threadnest", "env": {"preview": {"backend": {}}}}
            )
        )

    def test_local_native_platform_cannot_be_packaged_as_a_cloud_artifact(self):
        with (
            patch.object(frontend.platform, "system", return_value="Darwin"),
            self.assertRaisesRegex(ValueError, "Linux amd64"),
        ):
            frontend.package(self.directory, self.archive, self.revision)

    def test_linux_packaging_preserves_artifact_revision_and_rejects_symlinks(self):
        build = self.directory / "build"
        build.mkdir()
        (build / "deployment-manifest.json").write_text('{"version":1}')
        (build / "server.js").write_text('console.log("server");')
        with (
            patch.object(frontend.platform, "system", return_value="Linux"),
            patch.object(frontend.platform, "machine", return_value="x86_64"),
        ):
            frontend.package(build, self.archive, self.revision)
            frontend.validate_archive(self.archive, self.revision)
            (build / "outside").symlink_to(ROOT / "README.md")
            with self.assertRaisesRegex(ValueError, "symlinks"):
                frontend.package(build, self.archive, self.revision)

    def test_account_mismatch_blocks_frontend_and_variable_mutations(self):
        self.release.sts.get_caller_identity.return_value = {"Account": "wrong"}
        with self.assertRaisesRegex(ValueError, "account mismatch"):
            self.release.configure(self.revision)
        self.release.amplify.get_app.assert_not_called()
        self.release.amplify.put_environment_variables.assert_not_called()

    def test_failed_deployment_never_reports_success(self):
        self.release.amplify.create_deployment.return_value = {
            "DeploymentId": "deployment-one"
        }
        self.release.amplify.get_deployment.return_value = {"Status": "FAILED"}
        with self.assertRaisesRegex(RuntimeError, "deployment-one failed"):
            self.release.deploy("source", self.revision)

    def test_first_release_reuses_tested_artifact_after_learning_the_actual_url(self):
        self.artifact()
        self.release.configure = Mock(return_value=None)
        self.release.upload = Mock(return_value="source-upload")
        self.release.origin = Mock(
            return_value="https://preview-threadnest.amplify.app"
        )
        self.release.variables = Mock()
        self.release.deploy = Mock(
            side_effect=[
                {"DeploymentId": "first"},
                {
                    "DeploymentId": "second",
                    "EnvironmentVariables": [
                        {
                            "Key": "APP_ORIGIN",
                            "Value": "https://preview-threadnest.amplify.app",
                        },
                        {"Key": "RELEASE_REVISION", "Value": self.revision},
                    ],
                },
            ]
        )
        # Health succeeds, a valid-origin empty form reaches validation (422), and a foreign origin is denied.
        health = Mock()
        health.__enter__ = Mock(return_value=health)
        health.__exit__ = Mock(return_value=False)
        health.read.return_value = json.dumps(
            {"status": "ok", "revision": self.revision}
        ).encode()
        responses = [
            health,
            frontend.HTTPError(
                "https://preview-threadnest.amplify.app", 422, "invalid", None, None
            ),
            frontend.HTTPError(
                "https://preview-threadnest.amplify.app", 403, "forbidden", None, None
            ),
        ]
        with (
            patch.object(frontend, "urlopen", side_effect=responses),
            patch.dict(
                frontend.os.environ, {"GITHUB_OUTPUT": "", "GITHUB_STEP_SUMMARY": ""}
            ),
        ):
            self.release.release(self.archive, self.revision)
        self.assertEqual(self.release.deploy.call_count, 2)
        self.release.upload.assert_called_once_with(self.archive)
        self.release.variables.assert_called_once_with(
            {"APP_ORIGIN": "https://preview-threadnest.amplify.app"}
        )
        for call in self.release.deploy.call_args_list:
            self.assertEqual(call.args, ("source-upload", self.revision))

    def test_non_amplify_or_insecure_origin_is_rejected(self):
        for url in [
            "http://preview.amplify.app",
            "https://attacker.invalid",
            "https://user:password@preview.amplify.app",
            "https://preview.amplify.app/path",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                frontend.checked_origin(url)

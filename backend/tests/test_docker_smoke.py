"""Failure diagnostics must be emitted before disposable resources are removed."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "smoke_docker.py"


class DockerSmokeDiagnosticsTests(unittest.TestCase):
    def test_startup_failure_logs_diagnostics_before_cleanup(self):
        spec = importlib.util.spec_from_file_location("docker_smoke_under_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for diagnostics_exit in (0, 1):
            with self.subTest(diagnostics_exit=diagnostics_exit):
                operations = []

                def fake_run(command, **kwargs):
                    self.assertIn("--project-name", command)
                    project = command[command.index("--project-name") + 1]
                    self.assertTrue(project.startswith("threadnest-smoke-"))
                    for key in ("DOCKER_POSTGRES_PASSWORD", "DOCKER_JWT_SECRET_KEY", "DOCKER_API_PORT"):
                        self.assertNotIn(key, kwargs["env"])
                    if "up" in command:
                        operations.append("up")
                        return subprocess.CompletedProcess(command, 1, "", "intentional startup failure")
                    if "logs" in command:
                        operations.append("logs")
                        self.assertEqual(command[command.index("--tail") + 1], "60")
                        return subprocess.CompletedProcess(command, diagnostics_exit, "x" * 20000 + "DIAGNOSTIC_MARKER", "")
                    self.assertIn("down", command)
                    operations.append("down")
                    self.assertIn("--volumes", command)
                    return subprocess.CompletedProcess(command, 0, "", "")

                output = StringIO()
                with patch.object(module.subprocess, "run", side_effect=fake_run):
                    with redirect_stdout(output):
                        with self.assertRaisesRegex(RuntimeError, "intentional startup failure"):
                            module.main()
                self.assertEqual(operations, ["up", "logs", "down"])
                self.assertIn("DIAGNOSTIC_MARKER", output.getvalue())
                self.assertLess(len(output.getvalue()), 17000)

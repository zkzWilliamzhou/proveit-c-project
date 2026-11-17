import os
import tempfile
import unittest
from pathlib import Path

from proveit.config import Config, load_config
from proveit.policy import REDACTED
from proveit.sandbox import Workspace, run_bounded

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(FIXTURE)

    def test_basic_execution(self):
        with Workspace(FIXTURE, self.config) as ws:
            result = run_bounded(["python3", "-c", "print('hello')"], ws, self.config)
        self.assertTrue(result.ok)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.stdout.strip(), b"hello")

    def test_exit_code_is_reported(self):
        with Workspace(FIXTURE, self.config) as ws:
            result = run_bounded(["python3", "-c", "raise SystemExit(3)"], ws, self.config)
        self.assertEqual(result.exit_code, 3)
        self.assertTrue(result.ok)

    def test_shell_is_never_used(self):
        with Workspace(FIXTURE, self.config) as ws:
            refused = run_bounded(["sh", "-c", "echo hijacked"], ws, self.config)
            literal = run_bounded(
                ["python3", "-c", "print('a; b')"], ws, self.config
            )
        self.assertEqual(refused.error, "executable not allowlisted")
        self.assertEqual(refused.exit_code, None)
        self.assertEqual(literal.stdout.strip(), b"a; b")

    def test_timeout_kills_process_group(self):
        config = Config(timeout_seconds=0.4, cpu_seconds=1)
        with Workspace(FIXTURE, config) as ws:
            result = run_bounded(
                ["python3", "-c", "import time; time.sleep(30)"], ws, config
            )
        self.assertTrue(result.timed_out)
        self.assertEqual(result.error, "wall-clock timeout")
        self.assertFalse(result.ok)

    def test_output_cap_truncates(self):
        config = Config(max_output_bytes=1024, timeout_seconds=5.0)
        with Workspace(FIXTURE, config) as ws:
            result = run_bounded(
                ["python3", "-c", "print('x' * 200000)"], ws, config
            )
        self.assertTrue(result.truncated)
        self.assertLessEqual(len(result.stdout), 1024)
        self.assertFalse(result.ok)

    def test_workspace_copies_files_and_skips_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.txt").write_text("keep", encoding="utf-8")
            outside = Path(tempfile.mkdtemp())
            try:
                (outside / "secret.txt").write_text("secret", encoding="utf-8")
                os.symlink(str(outside / "secret.txt"), str(root / "link.txt"))
                with Workspace(root, Config()) as ws:
                    self.assertTrue((ws.path / "keep.txt").is_file())
                    self.assertFalse((ws.path / "link.txt").exists())
                    self.assertEqual(oct(ws.path.stat().st_mode & 0o777), "0o700")
            finally:
                import shutil
                shutil.rmtree(outside, ignore_errors=True)

    def test_child_environment_is_scrubbed(self):
        with Workspace(FIXTURE, self.config) as ws:
            result = run_bounded(
                ["python3", "-c", "import os; print('PYTHONPATH' in os.environ)"],
                ws, self.config,
            )
        self.assertEqual(result.stdout.strip(), b"False")

    def test_secret_is_redacted_before_storage(self):
        from proveit.evaluate import _command_evidence

        token = "ghp_" + "A" * 30
        with Workspace(FIXTURE, self.config) as ws:
            result = run_bounded(
                ["python3", "-c", f"print('{token}')"], ws, self.config
            )
        evidence = _command_evidence(result)
        self.assertIn(REDACTED, evidence["stdout_excerpt"])
        self.assertNotIn(token, str(evidence))


if __name__ == "__main__":
    unittest.main()

import os
import tempfile
import unittest
from pathlib import Path

from proveit.config import Config, load_config
from proveit.policy import (
    REDACTED,
    UnsafePath,
    redact,
    resolve_executable,
    resolve_safe,
    safe_exists,
    safe_is_dir,
    safe_read_text,
    scrub_env,
    tree_hash,
)

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(FIXTURE)

    def test_allowlist_rejects_shell_and_absolute_paths(self):
        self.assertIsNone(resolve_executable(["sh", "-c", "echo 1"], self.config))
        self.assertIsNone(resolve_executable(["/bin/echo", "1"], self.config))
        self.assertIsNone(resolve_executable(["python3;rm", "-c", "x"], self.config))
        self.assertIsNone(resolve_executable([], self.config))

    def test_allowlist_resolves_to_absolute_path(self):
        resolved = resolve_executable(["python3", "-c", "pass"], self.config)
        self.assertIsNotNone(resolved)
        self.assertTrue(os.path.isabs(resolved[0]))

    def test_env_has_no_credentials_or_hooks(self):
        os.environ["PROVEIT_TEST_TOKEN"] = "ghp_" + "A" * 30
        os.environ["PYTHONPATH"] = "/tmp/evil"
        try:
            env = scrub_env(Path("/tmp/ws"))
        finally:
            os.environ.pop("PROVEIT_TEST_TOKEN", None)
            os.environ.pop("PYTHONPATH", None)
        self.assertNotIn("PROVEIT_TEST_TOKEN", env)
        self.assertNotIn("PYTHONPATH", env)
        self.assertNotIn("LD_PRELOAD", env)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertEqual(env["NO_PROXY"], "*")
        self.assertTrue(all("TOKEN" not in k.upper() for k in env))

    def test_redaction_hits_common_token_shapes(self):
        blob = (
            "ghp_" + "A" * 30 + " AKIAIOSFODNN7EXAMPLE "
            'password=hunter2000 sk-' + "b" * 24
        )
        out = redact(blob)
        self.assertIn(REDACTED, out)
        self.assertNotIn("hunter2000", out)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", out)

    def test_absolute_and_parent_paths_refused(self):
        for bad in ("/etc/passwd", "../secret.txt", "a/../../x.md", "C:\\windows"):
            with self.subTest(bad=bad), self.assertRaises(UnsafePath):
                resolve_safe(FIXTURE, bad)

    def test_symlink_component_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = Path(tempfile.mkdtemp())
            try:
                (outside / "secret.txt").write_text("secret", encoding="utf-8")
                os.symlink(str(outside / "secret.txt"), str(root / "link.txt"))
                with self.assertRaises(UnsafePath):
                    resolve_safe(root, "link.txt")
            finally:
                import shutil
                shutil.rmtree(outside, ignore_errors=True)

    def test_safe_helpers(self):
        self.assertTrue(safe_exists(FIXTURE, "README.md"))
        self.assertFalse(safe_exists(FIXTURE, "absent.md"))
        self.assertTrue(safe_is_dir(FIXTURE, "."))
        self.assertIn("golden transcript", safe_read_text(FIXTURE, "README.md"))

    def test_tree_hash_is_deterministic_and_content_sensitive(self):
        a = tree_hash(FIXTURE, self.config)
        self.assertEqual(a, tree_hash(FIXTURE, self.config))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("one", encoding="utf-8")
            h1 = tree_hash(root, Config())
            (root / "README.md").write_text("two", encoding="utf-8")
            h2 = tree_hash(root, Config())
            self.assertNotEqual(h1, h2)

    def test_config_validation_rejects_bad_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "proveit.json").write_text('{"timeout_seconds": -1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(root)
            (root / "proveit.json").write_text('{"allowed_executables": "echo"}',
                                              encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(root)


if __name__ == "__main__":
    unittest.main()

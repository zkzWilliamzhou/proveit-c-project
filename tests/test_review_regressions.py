"""Regression tests for the eight red-team rounds in docs/REVIEW_LOG.md.

Every test here failed before its round's fix. Do not delete them.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proveit.cli import main
from proveit.config import Config, load_config
from proveit.drift import compare
from proveit.evaluate import _command_evidence, evaluate_all
from proveit.extract import extract_claims
from proveit.ledger import LedgerError, build_ledger, write_ledger
from proveit.model import Claim, Finding
from proveit.policy import REDACTED, resolve_executable
from proveit.sandbox import Workspace, run_bounded

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


class ReviewRegressionTests(unittest.TestCase):
    def test_round1_multiline_directive_is_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# X\n\n<!-- proveit: FILE_EXISTS\n README.md -->\n", encoding="utf-8"
            )
            claims = extract_claims(root, Config())
            self.assertEqual(len(claims), 1)
            self.assertEqual(claims[0].kind, "FILE_EXISTS")
            self.assertEqual(claims[0].args, ("README.md",))

    def test_round2_refused_argv_is_redacted(self):
        cfg = load_config(FIXTURE)
        token = "ghp_" + "A" * 30
        with Workspace(FIXTURE, cfg) as ws:
            result = run_bounded(["sh", "-c", "echo " + token], ws, cfg)
        evidence = _command_evidence(result)
        self.assertEqual(result.error, "executable not allowlisted")
        self.assertIn(REDACTED, " ".join(evidence["argv"]))
        self.assertNotIn(token, json.dumps(evidence))

    def test_round3_orphaned_descendant_does_not_fake_a_timeout(self):
        cfg = Config(timeout_seconds=3.0, cpu_seconds=10)
        code = (
            "import subprocess,sys; "
            "subprocess.Popen(['python3','-c','import time;time.sleep(20)']); "
            "print('DONE')"
        )
        with Workspace(FIXTURE, cfg) as ws:
            result = run_bounded(["python3", "-c", code], ws, cfg)
        self.assertFalse(result.timed_out, result.error)
        self.assertEqual(result.exit_code, 0)
        self.assertIn(b"DONE", result.stdout)
        self.assertTrue(result.ok)

    def test_round4_symlinked_lock_file_is_rejected(self):
        cfg = load_config(FIXTURE)
        ledger = build_ledger([], FIXTURE, cfg, "1.0.0")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            victim = Path(tmp) / "outside-target"
            os.symlink(str(victim), str(path) + ".lock")
            with self.assertRaises(LedgerError):
                write_ledger(path, ledger)
            self.assertFalse(victim.exists())

    def test_round4_fifo_lock_file_is_rejected(self):
        cfg = load_config(FIXTURE)
        ledger = build_ledger([], FIXTURE, cfg, "1.0.0")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            os.mkfifo(str(path) + ".lock")
            with self.assertRaises(LedgerError):
                write_ledger(path, ledger)

    def test_round5_verified_to_untestable_is_a_degradation(self):
        claim = Claim("FILE_EXISTS", ("x.md",), "README.md", 1)
        root = FIXTURE
        cfg = load_config(FIXTURE)
        base = build_ledger(
            [Finding(claim, "VERIFIED", "exists", {"type": "path"})], root, cfg, "1.0.0"
        )
        head = build_ledger(
            [Finding(claim, "UNTESTABLE", "no checker", {"type": "path"})],
            root, cfg, "1.0.0",
        )
        result = compare(base, head)
        self.assertEqual(len(result["degradations"]), 1)
        self.assertEqual(result["regressions"], [])
        with tempfile.TemporaryDirectory() as tmp:
            base_path, head_path = Path(tmp) / "base.json", Path(tmp) / "head.json"
            write_ledger(base_path, base)
            write_ledger(head_path, head)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["drift", "--root", str(root), "--base", str(base_path),
                             "--head", str(head_path)])
            self.assertEqual(code, 1)
            self.assertIn("degradations=1", buf.getvalue())

    def test_round6_trusted_interpreter_fallback(self):
        cfg = Config()
        with mock.patch("proveit.policy.shutil.which", return_value=None):
            resolved = resolve_executable(["python3", "-c", "pass"], cfg)
        self.assertIsNotNone(resolved)
        self.assertTrue(os.path.isabs(resolved[0]))
        self.assertEqual(os.path.dirname(resolved[0]),
                         os.path.dirname(os.path.abspath(__import__("sys").executable)))

    def test_round6_setup_cfg_carries_metadata_fallback(self):
        text = (ROOT / "setup.cfg").read_text(encoding="utf-8")
        self.assertIn("name = proveit", text)
        self.assertIn("version = 1.0.0", text)
        self.assertIn("packages = proveit", text)

    def test_round7_readme_drift_example_is_real(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("pyproject.toml from 1.0.0 to 9.9.9", text)
        self.assertNotIn("# ... delete docs/missing.md, or change a version ...", text)
        self.assertNotIn("\u2014", text)

    def test_round9_oversized_directive_is_not_silently_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS " + "a" * 5000 + ".md -->\n", encoding="utf-8"
            )
            claims = extract_claims(root, Config())
            findings = evaluate_all(claims, root, Config())
        self.assertEqual(len(claims), 1)
        self.assertTrue(claims[0].origin.startswith("invalid-"))
        self.assertEqual(findings[0].verdict, "UNTESTABLE")
        self.assertIn("not checked", findings[0].detail)

    def test_round9_malformed_directive_is_not_silently_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: ../etc/passwd x -->\n", encoding="utf-8"
            )
            findings = evaluate_all(extract_claims(root, Config()), root, Config())
        self.assertTrue(findings)
        self.assertEqual(findings[0].verdict, "UNTESTABLE")

    def test_round11_golden_transcript_has_no_machine_paths(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "golden" / "transcript_v1.json").read_text(encoding="utf-8")
        )
        blob = json.dumps(data)
        self.assertIn("$FIXTURE", blob)
        self.assertNotIn("/data/workspace/", blob)
        self.assertNotIn("/tmp/verify-extract/", blob)
        for case in data["cases"]:
            for arg in case["argv"]:
                self.assertFalse(arg.startswith("/"), f"absolute argv in {case['name']}: {arg}")

    def test_round10_inline_code_syntax_does_not_create_a_phantom_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Guide\n\n"
                "A directive whose `<!-- proveit:` and `-->` sit on different lines "
                "is still just prose here.\n\n"
                "It also writes `` `<!-- proveit:` `` and `` `-->` `` with double backticks.\n\n"
                "```markdown\n<!-- proveit: FILE_EXISTS README.md -->\n```\n\n"
                "The `--json` flag exists.\n",
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
        explicit = [c for c in claims if c.origin in ("directive", "fence", "invalid-directive")]
        self.assertEqual([c.kind for c in explicit], ["FILE_EXISTS"])
        self.assertFalse([c for c in claims if c.origin.startswith("invalid-")])
        self.assertTrue(any(c.kind == "CLI_FLAG" for c in claims),
                        "heuristics must still read real backticked tokens")

    def test_round9_registry_and_adapter_shape(self):
        from proveit import checks

        self.assertEqual(
            sorted(checks.REGISTRY),
            ["CLI_FLAG", "CMD_EXIT", "CMD_OUTPUT", "DIR_EXISTS", "FILE_CONTAINS",
             "FILE_EXISTS", "NO_FILE", "VERSION_EQ"],
        )
        adapter = (ROOT / "proveit" / "evaluate.py").read_text(encoding="utf-8")
        self.assertLess(len(adapter.splitlines()), 40)
        self.assertIn("checks.run", adapter)

    def test_round8_claim_cap_emits_a_visible_untestable_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "\n".join("<!-- proveit: FILE_EXISTS f%d.md -->" % i for i in range(420)),
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
            findings = evaluate_all(claims, root, Config())
        caps = [f for f in findings if f.claim.origin == "cap"]
        self.assertTrue(caps, "no overflow marker was emitted")
        self.assertTrue(all(f.verdict == "UNTESTABLE" for f in caps))
        self.assertIn("not checked", caps[0].detail)


if __name__ == "__main__":
    unittest.main()

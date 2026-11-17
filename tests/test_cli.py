import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from proveit.cli import main
from proveit.config import load_config
from proveit.ledger import read_ledger

ROOT = Path(__file__).parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"
HANDOFF = Path(__file__).parent / "fixtures" / "agent_handoff.md"


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_version(self):
        code, out, _ = _run(["version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "1.0.0")

    def test_selftest_all_pass(self):
        code, out, _ = _run(["selftest"])
        self.assertEqual(code, 0)
        self.assertIn("SELFTEST 9/9", out)
        self.assertNotIn("[FAIL]", out)

    def test_scan_fixture_text(self):
        code, out, _ = _run(["scan", "--root", str(FIXTURE), "--no-ledger"])
        self.assertEqual(code, 0)
        self.assertIn("proveit truth table", out)
        self.assertIn("CONTRADICTED", out)
        self.assertIn("UNTESTABLE", out)
        self.assertIn("SKIPPED", out)
        self.assertIn("claims  VERIFIED=", out)

    def test_scan_json_is_canonical(self):
        code, out, _ = _run(["scan", "--root", str(FIXTURE), "--no-ledger", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["schema"], "proveit.scan.v1")
        self.assertEqual(sorted(data["findings"], key=lambda x: x["id"]), data["findings"])
        self.assertEqual(set(data["summary"]), {"VERIFIED", "CONTRADICTED", "UNTESTABLE", "SKIPPED"})

    def test_scan_writes_valid_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS README.md -->\n", encoding="utf-8"
            )
            code, _, _ = _run(["scan", "--root", str(root)])
            self.assertEqual(code, 0)
            ledger = read_ledger(root / "proveit.lock.json")
            self.assertEqual(ledger["schema"], "proveit.ledger.v1")

    def test_gate_fails_on_contradiction(self):
        code, out, _ = _run(["gate", "--root", str(FIXTURE), "--no-ledger"])
        self.assertEqual(code, 1)
        self.assertIn("gate: ", out)

    def test_gate_passes_on_clean_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS README.md -->\n", encoding="utf-8"
            )
            code, _, _ = _run(["gate", "--root", str(root), "--no-ledger"])
            self.assertEqual(code, 0)

    def test_strict_gate_includes_heuristics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "The `--verbose` flag exists.\n", encoding="utf-8"
            )
            normal, _, _ = _run(["gate", "--root", str(root), "--no-ledger"])
            strict, _, _ = _run(["gate", "--root", str(root), "--no-ledger", "--strict"])
            self.assertEqual(normal, 0)
            self.assertEqual(strict, 1)

    def test_require_verifiable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("<!-- proveit: PROSE x -->\n", encoding="utf-8")
            code, _, _ = _run(
                ["gate", "--root", str(root), "--no-ledger", "--require-verifiable"]
            )
            self.assertEqual(code, 1)

    def test_drift_reports_regression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS extra.md -->\n", encoding="utf-8"
            )
            (root / "extra.md").write_text("x", encoding="utf-8")
            _run(["scan", "--root", str(root)])
            base = Path(tmp) / "base.json"
            base.write_bytes((root / "proveit.lock.json").read_bytes())
            (root / "extra.md").unlink()
            _run(["scan", "--root", str(root)])
            code, out, _ = _run(
                ["drift", "--root", str(root), "--base", str(base),
                 "--head", str(root / "proveit.lock.json")]
            )
            self.assertEqual(code, 1)
            self.assertIn("VERIFIED -> CONTRADICTED", out)
            self.assertIn("regressions=1", out)

    def test_drift_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS README.md -->\n", encoding="utf-8"
            )
            _run(["scan", "--root", str(root)])
            path = root / "proveit.lock.json"
            code, out, _ = _run(
                ["drift", "--root", str(root), "--base", str(path),
                 "--head", str(path), "--json"]
            )
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["flipped"], [])

    def test_verify_handoff(self):
        code, out, _ = _run(
            ["verify", str(HANDOFF), "--root", str(ROOT), "--gate"]
        )
        self.assertIn("proveit truth table", out)
        self.assertIn("UNTESTABLE", out)
        self.assertEqual(code, 1)

    def test_verify_json(self):
        code, out, _ = _run(
            ["verify", str(HANDOFF), "--root", str(ROOT), "--json"]
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["findings"])

    def test_explain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS README.md -->\n", encoding="utf-8"
            )
            _run(["scan", "--root", str(root)])
            from proveit.ledger import read_ledger
            cid = read_ledger(root / "proveit.lock.json")["claims"][0]["id"]
            code, out, _ = _run(["explain", cid, "--root", str(root)])
            self.assertEqual(code, 0)
            self.assertIn("evidence:", out)
            self.assertIn("evidence_hash:", out)

    def test_explain_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: FILE_EXISTS README.md -->\n", encoding="utf-8"
            )
            _run(["scan", "--root", str(root)])
            code, _, err = _run(["explain", "nope", "--root", str(root)])
        self.assertEqual(code, 2)
        self.assertIn("claim not found", err)

    def test_demo(self):
        code, out, _ = _run(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("CONTRADICTED", out)

    def test_bad_root_errors_cleanly(self):
        code, _, err = _run(["scan", "--root", "/definitely/not/here"])
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_own_gate(self):
        code, out, _ = _run(["gate", "--root", str(ROOT), "--no-ledger"])
        self.assertEqual(code, 0, out)
        self.assertIn("gate: 0 failing", out)


if __name__ == "__main__":
    unittest.main()

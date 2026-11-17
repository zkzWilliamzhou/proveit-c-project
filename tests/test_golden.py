import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
GENERATOR = ROOT / "tools" / "make_golden.py"
CHECKER = ROOT / "tools" / "check_golden.py"
FROZEN = ROOT / "tests" / "golden" / "transcript_v1.json"


class GoldenTests(unittest.TestCase):
    def test_frozen_transcript_exists_and_has_all_cases(self):
        import json

        data = json.loads(FROZEN.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "proveit.golden.v1")
        self.assertTrue(data["frozen_before_refactor"])
        names = [c["name"] for c in data["cases"]]
        for expected in (
            "version", "selftest", "scan-text", "scan-json", "gate", "gate-strict",
            "verify", "explain-missing", "scan-with-ledger", "explain",
            "scan-after-change", "drift", "drift-json",
        ):
            self.assertIn(expected, names)

    def test_every_case_has_full_output(self):
        import json

        data = json.loads(FROZEN.read_text(encoding="utf-8"))
        for case in data["cases"]:
            self.assertIsInstance(case["exit_code"], int)
            self.assertIsInstance(case["argv"], list)
            self.assertIsInstance(case["stdout"], str)
            self.assertIsInstance(case["stderr"], str)
            self.assertNotIn("/data/workspace", case["stdout"])
            self.assertNotIn("/data/workspace", case["stderr"])

    def test_live_cli_matches_frozen_transcript(self):
        proc = subprocess.run(
            [sys.executable, str(CHECKER)], cwd=ROOT, capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("CHECK_GOLDEN PASS", proc.stdout)

    def test_golden_file_is_restored_after_comparison(self):
        import hashlib

        before = hashlib.sha256(FROZEN.read_bytes()).hexdigest()
        subprocess.run(
            [sys.executable, str(CHECKER)], cwd=ROOT, capture_output=True, text=True
        )
        self.assertEqual(hashlib.sha256(FROZEN.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()

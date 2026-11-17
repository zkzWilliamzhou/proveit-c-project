import tempfile
import unittest
from pathlib import Path

from proveit.config import Config, load_config
from proveit.evaluate import evaluate_all
from proveit.model import Claim, Finding, counts

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


def _one(claim, config=None, root=FIXTURE):
    return evaluate_all([claim], root, config or load_config(FIXTURE))[0]


class EvaluateTests(unittest.TestCase):
    def test_file_exists_both_verdicts(self):
        self.assertEqual(
            _one(Claim("FILE_EXISTS", ("README.md",), "r.md")).verdict, "VERIFIED"
        )
        self.assertEqual(
            _one(Claim("FILE_EXISTS", ("absent.md",), "r.md")).verdict, "CONTRADICTED"
        )

    def test_no_file(self):
        self.assertEqual(_one(Claim("NO_FILE", ("absent.md",), "r.md")).verdict, "VERIFIED")
        self.assertEqual(
            _one(Claim("NO_FILE", ("README.md",), "r.md")).verdict, "CONTRADICTED"
        )

    def test_dir_exists(self):
        self.assertEqual(_one(Claim("DIR_EXISTS", (".",), "r.md")).verdict, "VERIFIED")
        self.assertEqual(
            _one(Claim("DIR_EXISTS", ("absent.md",), "r.md")).verdict, "CONTRADICTED"
        )

    def test_file_contains(self):
        self.assertEqual(
            _one(Claim("FILE_CONTAINS", ("README.md", "golden transcript"), "r.md")).verdict,
            "VERIFIED",
        )
        self.assertEqual(
            _one(Claim("FILE_CONTAINS", ("README.md", "not present"), "r.md")).verdict,
            "CONTRADICTED",
        )

    def test_version_eq(self):
        self.assertEqual(_one(Claim("VERSION_EQ", ("1.2.3",), "r.md")).verdict, "VERIFIED")
        self.assertEqual(_one(Claim("VERSION_EQ", ("9.9.9",), "r.md")).verdict, "CONTRADICTED")

    def test_cli_flag(self):
        self.assertEqual(_one(Claim("CLI_FLAG", ("--json",), "r.md")).verdict, "VERIFIED")
        self.assertEqual(
            _one(Claim("CLI_FLAG", ("--no-such-flag",), "r.md")).verdict, "CONTRADICTED"
        )

    def test_cmd_exit(self):
        self.assertEqual(
            _one(Claim("CMD_EXIT", ("0", "python3", "-c", "pass"), "r.md")).verdict,
            "VERIFIED",
        )
        self.assertEqual(
            _one(Claim("CMD_EXIT", ("0", "python3", "-c", "raise SystemExit(2)"), "r.md")).verdict,
            "CONTRADICTED",
        )

    def test_cmd_output(self):
        self.assertEqual(
            _one(Claim("CMD_OUTPUT", ("hello", "python3", "-c", "print('hello')"), "r.md")).verdict,
            "VERIFIED",
        )
        self.assertEqual(
            _one(Claim("CMD_OUTPUT", ("nope", "python3", "-c", "print('hello')"), "r.md")).verdict,
            "CONTRADICTED",
        )

    def test_bad_regex_is_untestable_not_a_pass(self):
        finding = _one(Claim("CMD_OUTPUT", ("[", "python3", "-c", "pass"), "r.md"))
        self.assertEqual(finding.verdict, "UNTESTABLE")
        self.assertIn("bad pattern", finding.detail)

    def test_off_allowlist_is_skipped(self):
        finding = _one(Claim("CMD_EXIT", ("0", "sh", "-c", "echo hi"), "r.md"))
        self.assertEqual(finding.verdict, "SKIPPED")

    def test_shell_and_network_kinds_are_untestable(self):
        self.assertEqual(_one(Claim("PROSE", ("nope",), "r.md")).verdict, "UNTESTABLE")
        self.assertEqual(_one(Claim("NETWORK_OK", ("x",), "r.md")).verdict, "UNTESTABLE")
        self.assertEqual(_one(Claim("SHELL_EXEC", ("x",), "r.md")).verdict, "UNTESTABLE")

    def test_unsafe_path_is_untestable(self):
        finding = _one(Claim("FILE_EXISTS", ("../secret.txt",), "r.md"))
        self.assertEqual(finding.verdict, "UNTESTABLE")
        self.assertIn("unsafe path", finding.detail)

    def test_absolute_path_is_untestable(self):
        self.assertEqual(
            _one(Claim("FILE_EXISTS", ("/etc/passwd",), "r.md")).verdict, "UNTESTABLE"
        )

    def test_unknown_kind_is_untestable(self):
        self.assertEqual(_one(Claim("MADE_UP_KIND", ("x",), "r.md")).verdict, "UNTESTABLE")

    def test_missing_arguments_are_untestable(self):
        self.assertEqual(_one(Claim("FILE_EXISTS", (), "r.md")).verdict, "UNTESTABLE")
        self.assertEqual(_one(Claim("CMD_EXIT", ("0",), "r.md")).verdict, "UNTESTABLE")
        self.assertEqual(_one(Claim("VERSION_EQ", (), "r.md")).verdict, "UNTESTABLE")

    def test_every_finding_has_evidence_and_hash(self):
        claims = [
            Claim("FILE_EXISTS", ("README.md",), "r.md"),
            Claim("PROSE", ("x",), "r.md"),
            Claim("CMD_EXIT", ("0", "sh", "-c", "x"), "r.md"),
        ]
        for finding in evaluate_all(claims, FIXTURE, load_config(FIXTURE)):
            self.assertIsInstance(finding, Finding)
            self.assertIsInstance(finding.evidence, dict)
            self.assertEqual(len(finding.evidence_hash), 64)

    def test_checker_failure_is_never_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("x", encoding="utf-8")
            config = Config(help_command=("python3", "-c", "raise SystemExit(1)"))
            finding = _one(Claim("CLI_FLAG", ("--json",), "r.md"), config, root)
            self.assertEqual(finding.verdict, "CONTRADICTED")

    def test_counts_from_real_findings(self):
        claims = [
            Claim("FILE_EXISTS", ("README.md",), "r.md"),
            Claim("FILE_EXISTS", ("absent.md",), "r.md"),
        ]
        got = counts(evaluate_all(claims, FIXTURE, load_config(FIXTURE)))
        self.assertEqual(got["VERIFIED"], 1)
        self.assertEqual(got["CONTRADICTED"], 1)


if __name__ == "__main__":
    unittest.main()

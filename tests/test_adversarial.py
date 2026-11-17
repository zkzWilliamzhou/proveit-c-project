import tempfile
import unittest
from pathlib import Path

from proveit.cli import main
from proveit.config import Config
from proveit.evaluate import evaluate_all
from proveit.extract import extract_claims
from proveit.model import Claim
from proveit.policy import REDACTED, resolve_safe, UnsafePath

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"
ROOT = Path(__file__).parent.parent


class AdversarialTests(unittest.TestCase):
    def test_missing_intermediate_directory_is_contradicted_not_untestable(self):
        claims = [
            Claim("FILE_EXISTS", ("no/such/dir/file.md",), "r.md"),
            Claim("NO_FILE", ("no/such/dir/file.md",), "r.md"),
        ]
        findings = evaluate_all(claims, FIXTURE, Config())
        self.assertEqual(findings[0].verdict, "CONTRADICTED")
        self.assertEqual(findings[1].verdict, "VERIFIED")

    def test_hostile_path_shapes_are_all_rejected(self):
        hostile = (
            "/etc/passwd", "../secret.txt", "a/../b/../../c", "..", "",
            "a\\b\\c", "x\x00y", "a/" + "b" * 5000, "C:/Windows/system.ini",
            "//server/share", "~/secret",
        )
        for rel in hostile:
            with self.subTest(rel=rel[:40]), self.assertRaises(UnsafePath):
                resolve_safe(FIXTURE, rel)

    def test_deep_traversal_inside_repo_is_rejected(self):
        with self.assertRaises(UnsafePath):
            resolve_safe(FIXTURE, "a/b/c/../../../../etc/passwd")

    def test_huge_regex_is_rejected_without_running(self):
        finding = evaluate_all(
            [Claim("CMD_OUTPUT", ("x" * 5000, "python3", "-c", "pass"), "r.md")],
            FIXTURE, Config(),
        )[0]
        self.assertEqual(finding.verdict, "UNTESTABLE")
        self.assertIn("pattern too long", finding.detail)

    def test_oversized_claim_line_is_visible_not_dropped(self):
        # Round 9: dropping an unparseable claim silently used to be the expected
        # behaviour. A fail-closed verifier must show it as UNTESTABLE instead.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: CMD_EXIT 0 python3 -c " + "A" * 5000 + " -->\n",
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
            self.assertEqual(len(claims), 1)
            self.assertTrue(claims[0].origin.startswith("invalid-"))
            finding = evaluate_all(claims, root, Config())[0]
            self.assertEqual(finding.verdict, "UNTESTABLE")
            self.assertIn("not checked", finding.detail)

    def test_metacharacters_are_data_not_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: CMD_EXIT 0 echo $(whoami) `id` ${HOME} | tee x -->\n",
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
            self.assertEqual(len(claims), 1)
            joined = " ".join(claims[0].args)
            for token in ("$(whoami)", "`id`", "${HOME}", "|"):
                self.assertIn(token, joined)
            finding = evaluate_all(claims, root, Config())[0]
            # echo is allowlisted and receives the metacharacters as literal argv
            # elements. No shell ran, so nothing expanded and the exit code matched.
            self.assertEqual(finding.verdict, "VERIFIED")
            self.assertIn("$(whoami)", " ".join(finding.evidence["argv"]))
            self.assertIn("$(whoami)", finding.evidence["stdout_excerpt"])

    def test_credential_shaped_detail_is_redacted(self):
        token = "ghp_" + "A" * 30
        from proveit.model import Finding

        finding = Finding(
            Claim("PROSE", (), "r.md"), "UNTESTABLE", f"leaked {token}", {"type": "prose"}
        )
        self.assertNotIn(token, str(finding.to_dict()))
        self.assertIn(REDACTED, finding.to_dict()["detail"])

    def test_cli_rejects_hostile_root_without_traceback(self):
        import contextlib
        import io

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main(["scan", "--root", str(FIXTURE / "README.md")])
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err.getvalue())

    def test_off_allowlist_executable_is_skipped(self):
        finding = evaluate_all(
            [Claim("CMD_EXIT", ("0", "curl", "https://example.invalid"), "r.md")],
            FIXTURE, Config(),
        )[0]
        self.assertEqual(finding.verdict, "SKIPPED")
        self.assertEqual(finding.evidence["error"], "executable not allowlisted")

    def test_unknown_check_kind_is_untestable(self):
        finding = evaluate_all(
            [Claim("EXEC_ANYTHING", ("x",), "r.md")], FIXTURE, Config(),
        )[0]
        self.assertEqual(finding.verdict, "UNTESTABLE")
        self.assertIn("unknown check kind", finding.detail)


if __name__ == "__main__":
    unittest.main()

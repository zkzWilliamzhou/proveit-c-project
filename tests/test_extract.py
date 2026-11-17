import tempfile
import unittest
from pathlib import Path

from proveit.config import Config, load_config
from proveit.extract import extract_claims, parse_claim_line
from proveit.model import EXPLICIT, HEURISTIC

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


class ExtractTests(unittest.TestCase):
    def test_parse_claim_line_uses_shlex(self):
        self.assertEqual(
            parse_claim_line('FILE_CONTAINS README.md "hello world"'),
            ("FILE_CONTAINS", ("README.md", "hello world")),
        )

    def test_parse_rejects_metacharacters_as_shell(self):
        kind, args = parse_claim_line("CMD_EXIT 0 echo hi; rm -rf /")
        self.assertEqual(kind, "CMD_EXIT")
        self.assertIn(";", " ".join(args))
        self.assertIsInstance(args, tuple)

    def test_parse_rejects_bad_kind(self):
        self.assertIsNone(parse_claim_line("../../etc/passwd x"))
        self.assertIsNone(parse_claim_line(""))

    def test_fixture_extracts_explicit_claims(self):
        config = load_config(FIXTURE)
        claims = extract_claims(FIXTURE, config)
        kinds = [c.kind for c in claims]
        self.assertIn("FILE_EXISTS", kinds)
        self.assertIn("CMD_EXIT", kinds)
        self.assertIn("NETWORK_OK", kinds)
        self.assertIn("NO_FILE", kinds)
        self.assertTrue(all(c.confidence == EXPLICIT for c in claims
                            if c.origin in ("directive", "fence", "config")))

    def test_heuristics_are_marked_low_confidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "The `--verbose` flag exists. Version `2.0.0` ships `docs/guide.md`.\n",
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
        heuristics = [c for c in claims if c.origin == "heuristic"]
        self.assertEqual(len(heuristics), 3)
        self.assertTrue(all(c.confidence == HEURISTIC for c in heuristics))
        self.assertEqual(
            {c.kind for c in heuristics}, {"CLI_FLAG", "VERSION_EQ", "FILE_EXISTS"}
        )

    def test_duplicate_explicit_and_heuristic_claims_collapse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "<!-- proveit: CLI_FLAG --verbose -->\n"
                "The `--verbose` flag exists.\n",
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].origin, "directive")
        self.assertEqual(claims[0].confidence, EXPLICIT)

    def test_ids_are_unique(self):
        claims = extract_claims(FIXTURE, load_config(FIXTURE))
        self.assertEqual(len(claims), len({c.id for c in claims}))

    def test_extra_claims_from_config(self):
        config = Config(extra_claims=({"kind": "FILE_EXISTS", "args": ["README.md"]},))
        claims = extract_claims(FIXTURE, config)
        self.assertTrue(any(c.origin == "config" for c in claims))

    def test_directive_injection_shaped_text_stays_inert(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                '<!-- proveit: CMD_EXIT 0 echo "$(whoami)" `id` ${HOME} -->\n',
                encoding="utf-8",
            )
            claims = extract_claims(root, Config())
            self.assertEqual(len(claims), 1)
            self.assertEqual(claims[0].kind, "CMD_EXIT")
            self.assertEqual(claims[0].args[2], "$(whoami)")

    def test_unknown_kind_is_still_a_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("<!-- proveit: MADE_UP_KIND x -->\n",
                                            encoding="utf-8")
            claims = extract_claims(root, Config())
            self.assertEqual(claims[0].kind, "MADE_UP_KIND")


if __name__ == "__main__":
    unittest.main()

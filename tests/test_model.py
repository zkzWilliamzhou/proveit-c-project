import unittest

from proveit.model import Claim, Finding, canonical_json, counts, sha256_text


class ModelTests(unittest.TestCase):
    def test_stable_id_ignores_line_and_origin(self):
        a = Claim("FILE_EXISTS", ("README.md",), "README.md", 3)
        b = Claim("FILE_EXISTS", ("README.md",), "README.md", 99, "heuristic", "heuristic")
        self.assertEqual(a.id, b.id)

    def test_stable_id_normalises_whitespace(self):
        a = Claim("FILE_CONTAINS", ("README.md", "hello world"), "README.md", 1)
        b = Claim("FILE_CONTAINS", ("README.md", "hello   world"), "README.md", 1)
        self.assertEqual(a.id, b.id)

    def test_different_source_changes_id(self):
        a = Claim("FILE_EXISTS", ("x.md",), "a.md", 1)
        b = Claim("FILE_EXISTS", ("x.md",), "b.md", 1)
        self.assertNotEqual(a.id, b.id)

    def test_different_args_change_id(self):
        self.assertNotEqual(
            Claim("FILE_EXISTS", ("a.md",), "r.md").id,
            Claim("FILE_EXISTS", ("b.md",), "r.md").id,
        )

    def test_case_is_preserved_for_paths(self):
        self.assertNotEqual(
            Claim("FILE_EXISTS", ("README.md",), "r.md").id,
            Claim("FILE_EXISTS", ("readme.md",), "r.md").id,
        )

    def test_verdict_validation(self):
        with self.assertRaises(ValueError):
            Finding(Claim("PROSE", (), "r.md"), "MAYBE", "nope")

    def test_evidence_hash_is_stable_and_content_bound(self):
        f1 = Finding(Claim("PROSE", (), "r.md"), "UNTESTABLE", "x", {"b": 2, "a": 1})
        f2 = Finding(Claim("PROSE", (), "r.md"), "UNTESTABLE", "x", {"a": 1, "b": 2})
        f3 = Finding(Claim("PROSE", (), "r.md"), "UNTESTABLE", "x", {"a": 1, "b": 3})
        self.assertEqual(f1.evidence_hash, f2.evidence_hash)
        self.assertNotEqual(f1.evidence_hash, f3.evidence_hash)

    def test_canonical_json_is_sorted(self):
        self.assertEqual(canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}')

    def test_counts(self):
        c = Claim("PROSE", (), "r.md")
        got = counts([
            Finding(c, "VERIFIED", "a"),
            Finding(c, "VERIFIED", "b"),
            Finding(c, "UNTESTABLE", "c"),
        ])
        self.assertEqual(got["VERIFIED"], 2)
        self.assertEqual(got["CONTRADICTED"], 0)
        self.assertEqual(got["UNTESTABLE"], 1)
        self.assertEqual(got["SKIPPED"], 0)

    def test_sha256_text_matches_known_value(self):
        self.assertEqual(
            sha256_text("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )


if __name__ == "__main__":
    unittest.main()

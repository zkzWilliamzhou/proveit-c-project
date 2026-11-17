import unittest

from proveit.drift import compare


def _entry(cid, verdict):
    return {
        "id": cid,
        "kind": "FILE_EXISTS",
        "args": ["x.md"],
        "source": "README.md",
        "verdict": verdict,
        "evidence": {},
        "evidence_hash": "x",
    }


def _ledger(entries, tree="t"):
    return {"tree_hash": tree, "claims": entries}


class DriftTests(unittest.TestCase):
    def test_no_flips(self):
        result = compare(
            _ledger([_entry("a", "VERIFIED")], "one"),
            _ledger([_entry("a", "VERIFIED")], "two"),
        )
        self.assertEqual(result["flipped"], [])
        self.assertEqual(result["regressions"], [])
        self.assertEqual(result["unchanged_count"], 1)
        self.assertEqual(result["common_count"], 1)

    def test_regression_detected(self):
        result = compare(
            _ledger([_entry("a", "VERIFIED")], "one"),
            _ledger([_entry("a", "CONTRADICTED")], "two"),
        )
        self.assertEqual(len(result["flipped"]), 1)
        self.assertEqual(result["flipped"][0]["from"], "VERIFIED")
        self.assertEqual(result["flipped"][0]["to"], "CONTRADICTED")
        self.assertEqual(len(result["regressions"]), 1)
        self.assertEqual(result["repairs"], [])

    def test_repair_detected(self):
        result = compare(
            _ledger([_entry("a", "CONTRADICTED")]),
            _ledger([_entry("a", "VERIFIED")]),
        )
        self.assertEqual(len(result["repairs"]), 1)
        self.assertEqual(result["regressions"], [])

    def test_added_and_removed(self):
        result = compare(
            _ledger([_entry("a", "VERIFIED"), _entry("b", "VERIFIED")]),
            _ledger([_entry("a", "VERIFIED"), _entry("c", "VERIFIED")]),
        )
        self.assertEqual(result["added"], ["c"])
        self.assertEqual(result["removed"], ["b"])
        self.assertEqual(result["base_count"], 2)
        self.assertEqual(result["head_count"], 2)

    def test_line_number_change_keeps_identity(self):
        base = _ledger([_entry("a", "VERIFIED")])
        head = _ledger([dict(_entry("a", "VERIFIED"), line=87)])
        result = compare(base, head)
        self.assertEqual(result["flipped"], [])

    def test_untestable_to_verified_is_not_a_regression(self):
        result = compare(
            _ledger([_entry("a", "UNTESTABLE")]),
            _ledger([_entry("a", "VERIFIED")]),
        )
        self.assertEqual(len(result["flipped"]), 1)
        self.assertEqual(result["regressions"], [])
        self.assertEqual(result["repairs"], [])

    def test_verified_to_untestable_is_not_a_regression(self):
        result = compare(
            _ledger([_entry("a", "VERIFIED")]),
            _ledger([_entry("a", "UNTESTABLE")]),
        )
        self.assertEqual(len(result["flipped"]), 1)
        self.assertEqual(result["regressions"], [])


if __name__ == "__main__":
    unittest.main()

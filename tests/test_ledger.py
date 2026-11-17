import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from proveit.config import load_config
from proveit.ledger import (
    LedgerError,
    build_ledger,
    find_claim,
    ledger_hash,
    read_ledger,
    verify_ledger,
    write_ledger,
)
from proveit.model import Claim, Finding

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


def _ledger():
    claims = [
        Claim("FILE_EXISTS", ("README.md",), "README.md", 1),
        Claim("FILE_EXISTS", ("absent.md",), "README.md", 2),
    ]
    findings = [
        Finding(claims[0], "VERIFIED", "exists", {"type": "path", "exists": True}),
        Finding(claims[1], "CONTRADICTED", "missing", {"type": "path", "exists": False}),
    ]
    return build_ledger(findings, FIXTURE, load_config(FIXTURE), "1.0.0")


class LedgerTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            write_ledger(path, _ledger())
            loaded = read_ledger(path)
            self.assertEqual(loaded, _ledger())
            self.assertEqual(len(loaded["claims"]), 2)

    def test_atomic_write_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            path.write_text("old garbage", encoding="utf-8")
            write_ledger(path, _ledger())
            self.assertEqual(read_ledger(path)["ledger_hash"], _ledger()["ledger_hash"])
            self.assertFalse(list(Path(tmp).glob(".proveit-*.tmp")))

    def test_file_mode_is_private(self):
        if os.name != "posix":
            self.skipTest("POSIX only")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            write_ledger(path, _ledger())
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")

    def test_tampering_with_a_claim_is_detected(self):
        ledger = _ledger()
        target = next(c for c in ledger["claims"] if c["verdict"] == "VERIFIED")
        target["verdict"] = "CONTRADICTED"
        with self.assertRaises(LedgerError):
            verify_ledger(ledger)

    def test_tampering_with_evidence_is_detected(self):
        ledger = _ledger()
        target = next(c for c in ledger["claims"] if c["verdict"] == "VERIFIED")
        target["evidence"]["exists"] = False
        with self.assertRaises(LedgerError):
            verify_ledger(ledger)

    def test_tampering_on_disk_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            write_ledger(path, _ledger())
            data = json.loads(path.read_text(encoding="utf-8"))
            data["claims"].append(
                {"id": "injected", "evidence": {}, "evidence_hash": "deadbeef"}
            )
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(LedgerError):
                read_ledger(path)

    def test_wrong_schema_is_rejected(self):
        ledger = _ledger()
        ledger["schema"] = "something.else"
        ledger["ledger_hash"] = ledger_hash(ledger)
        with self.assertRaises(LedgerError):
            verify_ledger(ledger)

    def test_find_claim(self):
        ledger = _ledger()
        cid = next(c["id"] for c in ledger["claims"] if c["verdict"] == "VERIFIED")
        self.assertEqual(find_claim(ledger, cid)["verdict"], "VERIFIED")
        self.assertIsNone(find_claim(ledger, "missing"))

    def test_concurrent_writers_produce_a_valid_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            errors = []

            def writer(index):
                try:
                    ledger = _ledger()
                    ledger["tree_hash"] = f"tree-{index}"
                    ledger["ledger_hash"] = ledger_hash(ledger)
                    write_ledger(path, ledger)
                except Exception as exc:  # pragma: no cover
                    errors.append(exc)

            threads = [threading.Thread(target=writer, args=(i,)) for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            verify_ledger(read_ledger(path))

    def test_ledger_is_canonical_json_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proveit.lock.json"
            write_ledger(path, _ledger())
            raw = path.read_text(encoding="utf-8")
            self.assertTrue(raw.endswith("\n"))
            self.assertEqual(raw.count("\n"), 1)
            self.assertEqual(json.loads(raw), _ledger())


if __name__ == "__main__":
    unittest.main()

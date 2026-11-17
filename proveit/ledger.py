"""The claim ledger: versioned, hashed, atomically written, concurrency-safe."""
from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any

from .config import Config
from .model import SCHEMA, VERDICTS, Finding, canonical_json, sha256_text
from .policy import tree_hash

try:  # pragma: no cover - platform guard
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

LEDGER_NAME = "proveit.lock.json"


class LedgerError(ValueError):
    pass


def _claims_payload(ledger: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": ledger["schema"],
        "tool_version": ledger["tool_version"],
        "tree_hash": ledger["tree_hash"],
        "claims": ledger["claims"],
    }


def ledger_hash(ledger: dict[str, Any]) -> str:
    return sha256_text(canonical_json(_claims_payload(ledger)))


def build_ledger(findings: list[Finding], root: Path, config: Config,
                 tool_version: str) -> dict[str, Any]:
    ledger: dict[str, Any] = {
        "schema": SCHEMA,
        "tool_version": tool_version,
        "tree_hash": tree_hash(root, config),
        "claims": [f.to_dict() for f in sorted(findings, key=lambda x: x.claim.id)],
    }
    ledger["ledger_hash"] = ledger_hash(ledger)
    return ledger


def verify_ledger(ledger: dict[str, Any]) -> None:
    if not isinstance(ledger, dict):
        raise LedgerError("ledger is not an object")
    if ledger.get("schema") != SCHEMA:
        raise LedgerError("unsupported ledger schema")
    if not isinstance(ledger.get("claims"), list):
        raise LedgerError("claims must be a list")
    expected = ledger.get("ledger_hash")
    if expected != ledger_hash(ledger):
        raise LedgerError("ledger hash mismatch: file was modified")
    for entry in ledger["claims"]:
        if not isinstance(entry, dict):
            raise LedgerError("claim entry is not an object")
        if not isinstance(entry.get("id"), str) or not entry["id"]:
            raise LedgerError("claim entry has no id")
        if entry.get("verdict") not in VERDICTS:
            raise LedgerError(f"invalid verdict for {entry['id']}")
        evidence = entry.get("evidence")
        if not isinstance(evidence, dict):
            raise LedgerError(f"evidence is not an object for {entry['id']}")
        recorded = entry.get("evidence_hash")
        if recorded != sha256_text(canonical_json(evidence)):
            raise LedgerError(f"evidence hash mismatch for {entry['id']}")


def read_ledger(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if len(text) > 32 * 1024 * 1024:
        raise LedgerError("ledger too large")
    ledger = json.loads(text)
    verify_ledger(ledger)
    return ledger


def write_ledger(path: Path, ledger: dict[str, Any]) -> None:
    """Atomic replace under an exclusive lock, with fsync of file and directory."""
    verify_ledger(ledger)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (canonical_json(ledger) + "\n").encode("utf-8")
    lock_fd = None
    if fcntl is not None:
        lock_flags = (
            os.O_CREAT | os.O_RDWR
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            lock_fd = os.open(str(path) + ".lock", lock_flags, 0o600)
        except OSError as exc:
            raise LedgerError(f"cannot open ledger lock: {exc}") from exc
        if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
            os.close(lock_fd)
            raise LedgerError("ledger lock is not a regular file")
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".proveit-", suffix=".tmp", dir=str(path.parent))
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(tmp_fd, 0o600)
        with os.fdopen(tmp_fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_fd = -1
        os.replace(tmp_name, path)
        tmp_name = ""
        if os.name == "posix":
            try:
                dir_fd = os.open(str(path.parent),
                                 os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
    finally:
        if tmp_fd != -1:
            os.close(tmp_fd)
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        if lock_fd is not None:
            if fcntl is not None:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)


def find_claim(ledger: dict[str, Any], claim_id: str) -> dict[str, Any] | None:
    for entry in ledger.get("claims", []):
        if entry.get("id") == claim_id:
            return entry
    return None

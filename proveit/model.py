"""Domain objects. Kept small and immutable so the ledger stays reproducible."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

SCHEMA = "proveit.ledger.v1"
VERDICTS = ("VERIFIED", "CONTRADICTED", "UNTESTABLE", "SKIPPED")
EXPLICIT = "explicit"
HEURISTIC = "heuristic"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_ID_SPLIT = "\x1f"
_WS = re.compile(r"\s+")


def normalise_arg(arg: str) -> str:
    return _WS.sub(" ", arg.strip())


@dataclass(frozen=True)
class Claim:
    kind: str
    args: tuple[str, ...] = ()
    source: str = ""
    line: int = 0
    confidence: str = EXPLICIT
    origin: str = "directive"
    note: str = ""

    @property
    def id(self) -> str:
        """Stable identity. No line number, no note, no origin.

        A claim stays the same claim when somebody moves a paragraph. That is the whole
        reason `drift` can exist.
        """
        payload = _ID_SPLIT.join(
            [self.kind, *[normalise_arg(a) for a in self.args], self.source]
        )
        return sha256_text(payload)[:20]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "args": list(self.args),
            "source": self.source,
            "line": self.line,
            "confidence": self.confidence,
            "origin": self.origin,
            "note": self.note,
        }


@dataclass(frozen=True)
class Finding:
    claim: Claim
    verdict: str
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.verdict not in VERDICTS:
            raise ValueError(f"bad verdict: {self.verdict}")

    @property
    def evidence_hash(self) -> str:
        return sha256_text(canonical_json(self.evidence))

    def to_dict(self) -> dict[str, Any]:
        from .policy import redact

        d = self.claim.to_dict()
        d.update(
            {
                "id": self.claim.id,
                "verdict": self.verdict,
                "detail": redact(self.detail),
                "evidence": self.evidence,
                "evidence_hash": self.evidence_hash,
            }
        )
        return d


def counts(findings: list[Finding]) -> dict[str, int]:
    out = {v: 0 for v in VERDICTS}
    for f in findings:
        out[f.verdict] += 1
    return out

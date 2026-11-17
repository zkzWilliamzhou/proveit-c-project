"""Verdict drift between two ledgers. Uses stable claim IDs, never line numbers."""
from __future__ import annotations

from typing import Any


def compare(base: dict[str, Any], head: dict[str, Any]) -> dict[str, Any]:
    base_claims = {c["id"]: c for c in base.get("claims", [])}
    head_claims = {c["id"]: c for c in head.get("claims", [])}
    flipped = []
    for cid in sorted(set(base_claims) & set(head_claims)):
        before = base_claims[cid]["verdict"]
        after = head_claims[cid]["verdict"]
        if before != after:
            entry = head_claims[cid]
            flipped.append(
                {
                    "id": cid,
                    "kind": entry["kind"],
                    "args": entry["args"],
                    "source": entry["source"],
                    "from": before,
                    "to": after,
                }
            )
    added = sorted(set(head_claims) - set(base_claims))
    removed = sorted(set(base_claims) - set(head_claims))
    regressions = [f for f in flipped if f["from"] == "VERIFIED" and f["to"] == "CONTRADICTED"]
    degradations = [
        f for f in flipped
        if f["from"] == "VERIFIED" and f["to"] in ("UNTESTABLE", "SKIPPED")
    ]
    repairs = [f for f in flipped if f["from"] == "CONTRADICTED" and f["to"] == "VERIFIED"]
    return {
        "base_tree_hash": base.get("tree_hash"),
        "head_tree_hash": head.get("tree_hash"),
        "base_count": len(base_claims),
        "head_count": len(head_claims),
        "common_count": len(set(base_claims) & set(head_claims)),
        "flipped": flipped,
        "regressions": regressions,
        "degradations": degradations,
        "repairs": repairs,
        "added": added,
        "removed": removed,
        "unchanged_count": len(set(base_claims) & set(head_claims)) - len(flipped),
    }

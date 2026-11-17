"""Deterministic renderers. No colour, no clock, no locale-dependent ordering."""
from __future__ import annotations

import json
from typing import Any

from .model import Finding, canonical_json, counts


def _row(cells: list[str], widths: list[int]) -> str:
    return "  ".join(cell.ljust(width) for cell, width in zip(cells, widths)).rstrip()


def truth_table(findings: list[Finding], root: str = ".") -> str:
    lines = ["proveit truth table", f"root: {root}", ""]
    widths = [20, 13, 10, 46]
    lines.append(_row(["CLAIM ID", "VERDICT", "KIND", "DETAIL"], widths))
    lines.append("  ".join("-" * w for w in widths))
    for f in sorted(findings, key=lambda x: (x.claim.source, x.claim.line, x.claim.id)):
        lines.append(
            _row([f.claim.id, f.verdict, f.claim.kind[:10], f.detail[:46]], widths)
        )
    c = counts(findings)
    lines.append("")
    lines.append(
        f"{len(findings)} claims  "
        f"VERIFIED={c['VERIFIED']} CONTRADICTED={c['CONTRADICTED']} "
        f"UNTESTABLE={c['UNTESTABLE']} SKIPPED={c['SKIPPED']}"
    )
    return "\n".join(lines) + "\n"


def findings_json(findings: list[Finding], root: str, config: dict[str, Any]) -> str:
    payload = {
        "schema": "proveit.scan.v1",
        "root": root,
        "config": config,
        "summary": counts(findings),
        "findings": [f.to_dict() for f in sorted(findings, key=lambda x: x.claim.id)],
    }
    return canonical_json(payload) + "\n"


def drift_table(result: dict[str, Any]) -> str:
    lines = [
        "proveit claim drift",
        f"base: {result['base_tree_hash']}  head: {result['head_tree_hash']}",
        "",
        f"common={result['common_count']} unchanged={result['unchanged_count']} "
        f"flipped={len(result['flipped'])} "
        f"regressions={len(result['regressions'])} "
        f"degradations={len(result.get('degradations', []))} "
        f"repairs={len(result['repairs'])}",
        f"added={len(result['added'])} removed={len(result['removed'])}",
        "",
    ]
    if not result["flipped"]:
        lines.append("No claim changed verdict.")
    elif result["base_tree_hash"] == result["head_tree_hash"]:
        lines.append(
            "Warning: both ledgers share a tree fingerprint. A verdict changed "
            "without a change to the scanned documents."
        )
    for item in result["flipped"]:
        args = " ".join(item["args"])[:60]
        lines.append(
            f"  {item['id']}  {item['from']} -> {item['to']}  "
            f"{item['kind']} {args}  [{item['source']}]"
        )
    return "\n".join(lines) + "\n"


def drift_json(result: dict[str, Any]) -> str:
    return json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def explain(entry: dict[str, Any]) -> str:
    keys = (
        "id", "kind", "args", "source", "line", "confidence", "origin",
        "verdict", "detail", "evidence_hash",
    )
    lines = [f"{k}: {entry.get(k)}" for k in keys]
    lines.append("evidence:")
    lines.append(json.dumps(entry.get("evidence", {}), sort_keys=True, indent=2,
                            ensure_ascii=False))
    return "\n".join(lines) + "\n"

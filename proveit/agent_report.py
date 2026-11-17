"""Falsify an AI agent's final report.

Prose completion statements are recorded as UNTESTABLE claims rather than believed. A claim
that the agent cannot support with a file, a flag or a re-runnable command never becomes
VERIFIED. That is the same rule the boss applied to every agent handoff in this repo.
"""
from __future__ import annotations

import re
from pathlib import Path

from .extract import _BACKTICK, parse_claim_line
from .model import EXPLICIT, Claim

_DIRECTIVE = re.compile(r"<!--\s*proveit:\s*(.*?)\s*-->", re.DOTALL)
_CHECK_ITEM = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$")
_TEST_WORDS = re.compile(r"(?i)\b(tests?|suite|pytest|unittest|build|lint|ci)\b.*\b(pass|passed|passing|green|clean|ok)\b")
_ACTION_WORDS = re.compile(r"(?i)\b(created|added|wrote|implemented|updated|generated|fixed)\b")
_COUNT_WORDS = re.compile(r"(?i)\b(\d+)\s+(tests?|checks?|files?)\s+(pass|passed|passing)\b")
_FLAG = re.compile(r"^--[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _tokens(text: str) -> list[str]:
    return [m.group(1).strip() for m in _BACKTICK.finditer(text)]


def _looks_like_path(token: str) -> bool:
    return "/" in token and "." in token.rsplit("/", 1)[-1] and not any(
        c in token for c in "*?$<>|&;(){}[]!"
    )


def _looks_like_command(tokens: list[str]) -> list[str] | None:
    for token in tokens:
        parts = token.split()
        if len(parts) >= 2 and re.fullmatch(r"[A-Za-z0-9_.+-]+", parts[0]):
            return parts
    return None


def extract_report_claims(report: Path, source: str | None = None) -> list[Claim]:
    text = report.read_text(encoding="utf-8", errors="replace")
    if len(text) > 4 * 1024 * 1024:
        text = text[: 4 * 1024 * 1024]
    name = source or report.name
    claims: list[Claim] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if len(line) > 4096 or "\x00" in line:
            continue
        for match in _DIRECTIVE.finditer(line):
            parsed = parse_claim_line(match.group(1))
            if parsed:
                kind, args = parsed
                claims.append(Claim(kind, args, name, number, EXPLICIT, "agent-report"))

        item = _CHECK_ITEM.match(line)
        body = item.group(2) if item else line
        tokens = _tokens(body)
        matched = False
        for token in tokens:
            if _looks_like_path(token):
                claims.append(Claim("FILE_EXISTS", (token,), name, number, EXPLICIT,
                                    "agent-report"))
                matched = True
            elif _FLAG.fullmatch(token):
                claims.append(Claim("CLI_FLAG", (token,), name, number, EXPLICIT,
                                    "agent-report"))
                matched = True
        command = _looks_like_command(tokens)
        if command and (_TEST_WORDS.search(body) or _ACTION_WORDS.search(body)):
            claims.append(Claim("CMD_EXIT", ("0", *command), name, number, EXPLICIT,
                                "agent-report"))
            matched = True
        if _TEST_WORDS.search(body) and not command:
            claims.append(Claim("PROSE", ("test outcome",), name, number, EXPLICIT,
                                "agent-report", "no re-runnable command was supplied"))
            matched = True
        if _COUNT_WORDS.search(body):
            claims.append(Claim("PROSE", ("counted outcome",), name, number, EXPLICIT,
                                "agent-report", "a count in prose is not evidence"))
            matched = True
        if item and not matched:
            claims.append(Claim("PROSE", (body.strip()[:80],), name, number, EXPLICIT,
                                "agent-report", "unfalsifiable checklist item"))
    seen: dict[str, Claim] = {}
    for claim in claims:
        seen.setdefault(claim.id, claim)
    return sorted(seen.values(), key=lambda c: (c.line, c.kind, c.args))

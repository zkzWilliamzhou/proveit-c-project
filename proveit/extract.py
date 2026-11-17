"""Deterministic claim extraction. No LLM, no guessing about prose meaning.

Explicit assertions come from `proveit:` directives and `proveit` fenced blocks. A small
number of mechanical heuristics are added for flags, paths and version strings; those are
labelled heuristic and are excluded from the default gate.

The extractor is fail-closed about volume: when a cap is hit it emits a visible UNTESTABLE
claim instead of silently dropping the remaining statements.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Iterable

from .config import Config
from .model import EXPLICIT, HEURISTIC, Claim
from .policy import safe_rel_paths

MAX_LINE = 4096
MAX_CLAIMS_PER_FILE = 400
MAX_CLAIMS_TOTAL = 4000

_DIRECTIVE = re.compile(r"<!--\s*proveit:\s*(.*?)\s*-->", re.DOTALL)
_PLAIN_DIRECTIVE = re.compile(r"^\s*proveit:\s*(.+?)\s*$")
_FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$")
_BACKTICK = re.compile(r"`([^`\n]{1,120})`")
_FLAG = re.compile(r"^--[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_VERSION = re.compile(r"^v?\d+\.\d+\.\d+$")
_PATH = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_./-]{0,180}\.[A-Za-z0-9]{1,12}$")
_BAD_PATH_CHARS = re.compile(r"[*?$<>|&;(){}\[\]!\\]")


def parse_claim_line(line: str) -> tuple[str, tuple[str, ...]] | None:
    """Parse one assertion line into (kind, args). shlex never executes anything."""
    if not line or len(line) > MAX_LINE or "\x00" in line:
        return None
    try:
        parts = shlex.split(line, posix=True)
    except ValueError:
        return None
    if not parts:
        return None
    kind = parts[0].upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,40}", kind):
        return None
    return kind, tuple(parts[1:])


def _overflow_claim(source: str, scope: str) -> Claim:
    return Claim(
        "PROSE",
        (f"claim cap exceeded ({scope})",),
        source,
        0,
        EXPLICIT,
        "cap",
        "too many claims; the remaining statements were not checked",
    )


def _invalid_claim(source: str, line: int, origin: str, snippet: str) -> Claim:
    """A statement proveit could not parse is still a statement. Show it, do not drop it."""
    return Claim(
        "PROSE",
        (snippet.strip()[:60] or "unparseable claim",),
        source,
        line,
        EXPLICIT,
        f"invalid-{origin}",
        "unparseable claim; not checked",
    )


def _documents(root: Path, config: Config) -> list[str]:
    docs = []
    for rel in safe_rel_paths(root, config):
        if rel.endswith(config.doc_suffixes):
            docs.append(rel)
    return sorted(docs)


def _mask_inline_code(text: str) -> str:
    """Blank out inline code spans, preserving length and newlines.

    Handles both `single` and ``double`` backtick delimiters, so a document that
    explains proveit's syntax cannot join `<!-- proveit:` and `-->` into a phantom
    claim. Only directive detection uses the masked copy; heuristic extraction still
    reads real backticked tokens. Fenced blocks have no closing delimiter on their
    own line, so they stay visible.
    """
    out: list[str] = []
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        ending = raw[len(body):]
        chars = list(body)
        i = 0
        while i < len(chars):
            if chars[i] != "`":
                i += 1
                continue
            j = i
            while j < len(chars) and chars[j] == "`":
                j += 1
            run = j - i
            k = j
            closed = -1
            while k < len(chars):
                if chars[k] == "`":
                    m = k
                    while m < len(chars) and chars[m] == "`":
                        m += 1
                    if m - k == run:
                        closed = m
                        break
                    k = m
                else:
                    k += 1
            if closed < 0:
                i = j
                continue
            for x in range(i, closed):
                chars[x] = " "
            i = closed
        out.append("".join(chars) + ending)
    return "".join(out)


def _directive_lines(text: str) -> set[int]:
    """Line numbers covered by a directive, including multi-line ones."""
    covered: set[int] = set()
    for match in _DIRECTIVE.finditer(_mask_inline_code(text)):
        start = text.count("\n", 0, match.start()) + 1
        end = start + match.group(0).count("\n")
        covered.update(range(start, end + 1))
    return covered


def _explicit_from_text(text: str, source: str) -> list[Claim]:
    claims: list[Claim] = []
    # Scan the whole document. A directive may wrap across lines. Inline code is
    # masked first so prose about the syntax does not become a phantom claim.
    masked = _mask_inline_code(text)
    for match in _DIRECTIVE.finditer(masked):
        number = text.count("\n", 0, match.start()) + 1
        original = text[match.start():match.end()]
        payload = _DIRECTIVE.search(original)
        payload_text = payload.group(1) if payload else ""
        parsed = parse_claim_line(payload_text)
        if parsed:
            kind, args = parsed
            claims.append(Claim(kind, args, source, number, EXPLICIT, "directive"))
        else:
            claims.append(_invalid_claim(source, number, "directive", payload_text))
        if len(claims) >= MAX_CLAIMS_PER_FILE:
            return claims[:MAX_CLAIMS_PER_FILE] + [_overflow_claim(source, "file")]

    lines = text.splitlines()
    fence_marker = ""
    in_proveit_fence = False
    for number, line in enumerate(lines, start=1):
        fence = _FENCE_OPEN.match(line)
        if fence:
            marker, lang = fence.group(1), fence.group(2)
            if not fence_marker:
                fence_marker = marker[0] * 3
                in_proveit_fence = lang.lower() == "proveit"
            elif marker[0] == fence_marker[0]:
                fence_marker, in_proveit_fence = "", False
            continue
        if in_proveit_fence:
            plain = _PLAIN_DIRECTIVE.match(line)
            target = plain.group(1) if plain else line.strip()
            if target and not target.startswith("#"):
                parsed = parse_claim_line(target)
                if parsed:
                    kind, args = parsed
                    claims.append(Claim(kind, args, source, number, EXPLICIT, "fence"))
                else:
                    claims.append(_invalid_claim(source, number, "fence", target))
        if len(claims) >= MAX_CLAIMS_PER_FILE:
            return claims[:MAX_CLAIMS_PER_FILE] + [_overflow_claim(source, "file")]
    return claims


def _heuristics_from_text(text: str, source: str) -> list[Claim]:
    claims: list[Claim] = []
    skipped = _directive_lines(text)
    in_fence = False
    for number, line in enumerate(text.splitlines(), start=1):
        if _FENCE_OPEN.match(line):
            in_fence = not in_fence
            continue
        if in_fence or number in skipped or _PLAIN_DIRECTIVE.match(line):
            continue
        for match in _BACKTICK.finditer(line):
            token = match.group(1).strip()
            if _FLAG.fullmatch(token):
                claims.append(Claim("CLI_FLAG", (token,), source, number, HEURISTIC, "heuristic"))
            elif _VERSION.fullmatch(token):
                claims.append(Claim("VERSION_EQ", (token.lstrip("v"),), source, number,
                                    HEURISTIC, "heuristic"))
            elif _PATH.fullmatch(token) and "/" in token and not _BAD_PATH_CHARS.search(token):
                claims.append(Claim("FILE_EXISTS", (token,), source, number, HEURISTIC,
                                    "heuristic"))
        if len(claims) >= MAX_CLAIMS_PER_FILE:
            return claims[:MAX_CLAIMS_PER_FILE] + [_overflow_claim(source, "file heuristics")]
    return claims


def _dedupe(claims: Iterable[Claim]) -> list[Claim]:
    seen: dict[str, Claim] = {}
    for claim in claims:
        seen.setdefault(claim.id, claim)
    return sorted(seen.values(), key=lambda c: (c.source, c.line, c.kind, c.args))


def extract_claims(root: Path, config: Config) -> list[Claim]:
    claims: list[Claim] = []
    for rel in _documents(root, config):
        full = root / rel
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if len(text) > 4 * 1024 * 1024:
            claims.append(_overflow_claim(rel, "document too large"))
            continue
        claims.extend(_explicit_from_text(text, rel))
        claims.extend(_heuristics_from_text(text, rel))
    for item in config.extra_claims:
        claims.append(
            Claim(str(item["kind"]).upper(), tuple(item["args"]), "proveit.json", 0,
                  EXPLICIT, "config")
        )
    if len(claims) > MAX_CLAIMS_TOTAL:
        claims = claims[:MAX_CLAIMS_TOTAL] + [_overflow_claim("proveit", "total")]
    return _dedupe(claims)

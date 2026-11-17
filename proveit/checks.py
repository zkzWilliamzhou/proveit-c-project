"""The CheckRunner's deep module.

One public interface: `run(claim, ctx) -> Finding`. Everything behind it is private. Grouping all
checks here keeps the security decisions (safe paths, bounded processes, redaction) in one place
instead of spreading them across the CLI and the renderers.

Fail-closed rules:
  * an error in a checker is UNTESTABLE, never VERIFIED;
  * a refused executable is SKIPPED, never VERIFIED;
  * prose without a falsifiable check is UNTESTABLE.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import Config
from .model import Claim, Finding, sha256_bytes
from .policy import (
    UnsafePath,
    redact_bytes,
    resolve_safe,
    safe_exists,
    safe_is_dir,
    safe_read_text,
)
from .sandbox import Workspace, run_bounded

MAX_REGEX = 512
EXCERPT = 200


@dataclass(frozen=True)
class CheckContext:
    """Everything a Check needs. Callers build it once per run."""

    root: Path
    workspace: Workspace
    config: Config


def _path_evidence(rel: str, **extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {"type": "path", "path": rel}
    data.update(extra)
    return data


def _command_evidence(result, expected: str | None = None) -> dict[str, Any]:
    out = redact_bytes(result.stdout)
    err = redact_bytes(result.stderr)
    return {
        "type": "command",
        "argv": result.argv,
        "exit_code": result.exit_code,
        "stdout_sha256": sha256_bytes(out),
        "stderr_sha256": sha256_bytes(err),
        "stdout_bytes": len(out),
        "stderr_bytes": len(err),
        "stdout_excerpt": out[:EXCERPT].decode("utf-8", "replace"),
        "stderr_excerpt": err[:EXCERPT].decode("utf-8", "replace"),
        "truncated": result.truncated,
        "timed_out": result.timed_out,
        "error": result.error,
        "expected": expected,
    }


def _command_verdict(claim: Claim, argv: list[str], ctx: CheckContext,
                     predicate) -> Finding:
    result = run_bounded(argv, ctx.workspace, ctx.config)
    evidence = _command_evidence(result)
    if result.error == "executable not allowlisted":
        return Finding(claim, "SKIPPED", "executable is not on the allowlist", evidence)
    if not result.ok:
        return Finding(claim, "UNTESTABLE",
                       f"checker could not decide: {result.error}", evidence)
    try:
        verified, detail = predicate(result)
    except Exception as exc:  # pragma: no cover - defensive
        return Finding(claim, "UNTESTABLE", f"checker error: {type(exc).__name__}", evidence)
    return Finding(claim, "VERIFIED" if verified else "CONTRADICTED", detail, evidence)


def _path_checks(claim: Claim, ctx: CheckContext) -> Finding:
    """All four path claims share one safe-path adapter."""
    args = claim.args
    if not args:
        return Finding(claim, "UNTESTABLE", "missing path argument", {"type": "path"})
    rel = args[0]
    try:
        resolve_safe(ctx.root, rel)
        if claim.kind == "FILE_EXISTS":
            found = safe_exists(ctx.root, rel)
            return Finding(claim, "VERIFIED" if found else "CONTRADICTED",
                           f"path {'exists' if found else 'is missing'}: {rel}",
                           _path_evidence(rel, exists=found))
        if claim.kind == "NO_FILE":
            found = safe_exists(ctx.root, rel)
            return Finding(claim, "VERIFIED" if not found else "CONTRADICTED",
                           f"path {'is absent' if not found else 'exists'}: {rel}",
                           _path_evidence(rel, exists=found))
        if claim.kind == "DIR_EXISTS":
            found = safe_is_dir(ctx.root, rel)
            return Finding(claim, "VERIFIED" if found else "CONTRADICTED",
                           f"directory {'exists' if found else 'is missing'}: {rel}",
                           _path_evidence(rel, is_dir=found))
        if len(args) < 2:
            return Finding(claim, "UNTESTABLE", "missing needle argument",
                           _path_evidence(rel))
        text = safe_read_text(ctx.root, rel)
        needle = args[1]
        hit = needle in text
        return Finding(claim, "VERIFIED" if hit else "CONTRADICTED",
                       f"{'found' if hit else 'missing'} text in {rel}",
                       _path_evidence(rel, contains=hit, needle_sha256=hashlib
                                      .sha256(needle.encode()).hexdigest()[:16]))
    except UnsafePath as exc:
        return Finding(claim, "UNTESTABLE", f"unsafe path: {exc}",
                       _path_evidence(rel, unsafe=True))
    except OSError as exc:
        return Finding(claim, "UNTESTABLE", f"unreadable path: {type(exc).__name__}",
                       _path_evidence(rel, unreadable=True))


def _version_eq(claim: Claim, ctx: CheckContext) -> Finding:
    args = claim.args
    if not args:
        return Finding(claim, "UNTESTABLE", "missing version", {"type": "version"})
    try:
        pyproject = safe_read_text(ctx.root, "pyproject.toml")
    except (UnsafePath, OSError) as exc:
        return Finding(claim, "UNTESTABLE", f"cannot read pyproject.toml: {type(exc).__name__}",
                       {"type": "version"})
    match = re.search(r'^\s*version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)
    if not match:
        return Finding(claim, "UNTESTABLE", "no version string in pyproject.toml",
                       {"type": "version"})
    actual = match.group(1)
    wanted = args[0].lstrip("v")
    hit = actual == wanted
    return Finding(claim, "VERIFIED" if hit else "CONTRADICTED",
                   f"pyproject version {actual} vs claimed {wanted}",
                   {"type": "version", "actual": actual, "claimed": wanted})


def _cli_flag(claim: Claim, ctx: CheckContext) -> Finding:
    args = claim.args
    if not args:
        return Finding(claim, "UNTESTABLE", "missing flag", {"type": "command"})
    flag = args[0]
    argv = list(ctx.config.help_command)

    def check(result):
        blob = redact_bytes(result.stdout) + b"\n" + redact_bytes(result.stderr)
        hit = flag.encode("utf-8") in blob
        return hit, f"{'found' if hit else 'missing'} {flag} in help output"

    return _command_verdict(claim, argv, ctx, check)


def _cmd_exit(claim: Claim, ctx: CheckContext) -> Finding:
    args = claim.args
    if len(args) < 2:
        return Finding(claim, "UNTESTABLE", "CMD_EXIT needs an exit code and a command",
                       {"type": "command"})
    try:
        expected = int(args[0])
    except ValueError:
        return Finding(claim, "UNTESTABLE", "exit code is not an integer",
                       {"type": "command"})
    argv = list(args[1:])

    def check(result):
        hit = result.exit_code == expected
        return hit, f"exit {result.exit_code} vs claimed {expected}"

    return _command_verdict(claim, argv, ctx, check)


def _cmd_output(claim: Claim, ctx: CheckContext) -> Finding:
    args = claim.args
    if len(args) < 2:
        return Finding(claim, "UNTESTABLE", "CMD_OUTPUT needs a pattern and a command",
                       {"type": "command"})
    pattern = args[0]
    if len(pattern) > MAX_REGEX:
        return Finding(claim, "UNTESTABLE", "pattern too long", {"type": "command"})
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return Finding(claim, "UNTESTABLE", f"bad pattern: {exc}", {"type": "command"})
    argv = list(args[1:])

    def check(result):
        blob = redact_bytes(result.stdout).decode("utf-8", "replace")
        hit = regex.search(blob) is not None
        return hit, f"pattern {'matched' if hit else 'did not match'} stdout"

    return _command_verdict(claim, argv, ctx, check)


REGISTRY: dict[str, Callable[[Claim, CheckContext], Finding]] = {
    "FILE_EXISTS": _path_checks,
    "NO_FILE": _path_checks,
    "DIR_EXISTS": _path_checks,
    "FILE_CONTAINS": _path_checks,
    "VERSION_EQ": _version_eq,
    "CLI_FLAG": _cli_flag,
    "CMD_EXIT": _cmd_exit,
    "CMD_OUTPUT": _cmd_output,
}


def run(claim: Claim, ctx: CheckContext) -> Finding:
    """The only public interface. One claim in, one evidenced finding out."""
    kind = claim.kind
    try:
        if kind in ("PROSE", "NARRATIVE", "UNKNOWN"):
            return Finding(claim, "UNTESTABLE", claim.note or "no falsifiable assertion",
                           {"type": "prose", "note": claim.note})
        if kind.startswith("NETWORK_"):
            return Finding(claim, "UNTESTABLE",
                           "network truth cannot be checked offline",
                           {"type": "network", "disabled": True})
        if kind.startswith("SHELL_"):
            return Finding(claim, "UNTESTABLE", "shell execution is not supported",
                           {"type": "shell", "disabled": True})
        handler = REGISTRY.get(kind)
        if handler is None:
            return Finding(claim, "UNTESTABLE", f"unknown check kind: {kind}",
                           {"type": "unknown", "kind": kind})
        return handler(claim, ctx)
    except Exception as exc:  # a broken checker must never masquerade as a pass
        return Finding(claim, "UNTESTABLE", f"checker error: {type(exc).__name__}",
                       {"type": "error"})

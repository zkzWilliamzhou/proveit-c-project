"""Command line interface. Deterministic by default."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .agent_report import extract_report_claims
from .config import load_config
from .drift import compare
from .evaluate import evaluate_all
from .extract import extract_claims
from .ledger import (
    LEDGER_NAME,
    LedgerError,
    build_ledger,
    find_claim,
    read_ledger,
    write_ledger,
)
from .model import Claim, Finding, counts
from .policy import REDACTED, redact, resolve_executable, resolve_safe, UnsafePath
from .render import (
    drift_json,
    drift_table,
    explain,
    findings_json,
    truth_table,
)
from .sandbox import Workspace, run_bounded


class CliError(Exception):
    pass


def _root(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise CliError(f"not a directory: {value}")
    return path


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    parser.add_argument("--config", default=None, help="path to proveit.json")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="emit canonical JSON instead of a table")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proveit",
        description="Your docs, commits and agents make claims. proveit checks them against reality.",
    )
    parser.add_argument("--version", action="version", version=f"proveit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="extract claims, falsify them, write the ledger")
    _common(scan)
    scan.add_argument("--no-ledger", action="store_true", help="do not write proveit.lock.json")

    gate = sub.add_parser("gate", help="CI gate: fail when high-confidence claims are contradicted")
    _common(gate)
    gate.add_argument("--no-ledger", action="store_true")
    gate.add_argument("--require-verifiable", action="store_true",
                      help="also fail on UNTESTABLE and SKIPPED")
    gate.add_argument("--strict", action="store_true",
                      help="include heuristic claims in the failure set")

    drift = sub.add_parser("drift", help="compare two ledgers and show verdict flips")
    _common(drift)
    drift.add_argument("--base", required=True, help="path to the base ledger")
    drift.add_argument("--head", default=None, help="path to the head ledger (default: fresh scan)")

    verify = sub.add_parser("verify", help="falsify an AI agent's final report")
    verify.add_argument("report", help="path to the agent report (Markdown)")
    _common(verify)
    verify.add_argument("--gate", action="store_true", help="exit 1 on CONTRADICTED claims")

    exp = sub.add_parser("explain", help="show the evidence behind one claim")
    exp.add_argument("claim_id")
    exp.add_argument("--root", default=".")

    sub.add_parser("version", help="print the version")
    sub.add_parser("selftest", help="run internal security and consistency checks")
    sub.add_parser("demo", help="build a tiny repository that contains a false claim")
    return parser


def _scan(root: Path, config: Any) -> tuple[list[Finding], dict[str, Any]]:
    claims = extract_claims(root, config)
    findings = evaluate_all(claims, root, config)
    ledger = build_ledger(findings, root, config, __version__)
    return findings, ledger


def _write(root: Path, ledger: dict[str, Any], disabled: bool) -> None:
    if not disabled:
        write_ledger(root / LEDGER_NAME, ledger)


def _gate_failures(findings: list[Finding], config: Any, strict: bool,
                   require_verifiable: bool) -> list[Finding]:
    failures = []
    for finding in findings:
        if finding.verdict == "CONTRADICTED":
            if strict or config.low_confidence_gate or finding.claim.confidence == "explicit":
                failures.append(finding)
        if require_verifiable and finding.verdict in ("UNTESTABLE", "SKIPPED"):
            failures.append(finding)
    return failures


def _selftest(root: Path, config: Any) -> int:
    checks: list[tuple[str, bool]] = []
    fake = "ghp_" + "A" * 30
    checks.append(("secret redaction", REDACTED in redact(f"token={fake}")))
    checks.append(("shell refusal", resolve_executable(["sh", "-c", "echo 1"], config) is None))
    checks.append(("absolute path refusal", _refused(root, "/etc/passwd")))
    checks.append(("parent traversal refusal", _refused(root, "../secret.txt")))
    checks.append(("symlink refusal", _symlink_refused(root)))
    a = Claim("FILE_EXISTS", ("README.md",), "README.md", 3)
    b = Claim("FILE_EXISTS", ("README.md",), "README.md", 99)
    checks.append(("stable claim identity", a.id == b.id))
    with Workspace(root, config) as ws:
        result = run_bounded(["python3", "-c", "print('ok')"], ws, config)
        checks.append(("bounded execution", result.ok and result.exit_code == 0
                       and b"ok" in result.stdout))
    ledger = build_ledger([], root, config, __version__)
    tmp = Path(tempfile.mkdtemp(prefix="proveit-selftest-"))
    try:
        path = tmp / LEDGER_NAME
        write_ledger(path, ledger)
        loaded = read_ledger(path)
        checks.append(("ledger round trip", loaded["ledger_hash"] == ledger["ledger_hash"]))
        broken = json.loads(path.read_text(encoding="utf-8"))
        broken["claims"].append({"id": "injected", "evidence": {}, "evidence_hash": "x"})
        path.write_text(json.dumps(broken), encoding="utf-8")
        try:
            read_ledger(path)
            checks.append(("tamper detection", False))
        except LedgerError:
            checks.append(("tamper detection", True))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    passed = sum(1 for _, ok in checks if ok)
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"SELFTEST {passed}/{len(checks)}")
    return 0 if passed == len(checks) else 1


def _refused(root: Path, rel: str) -> bool:
    try:
        resolve_safe(root, rel)
        return False
    except UnsafePath:
        return True


def _symlink_refused(root: Path) -> bool:
    tmp = Path(tempfile.mkdtemp(prefix="proveit-symlink-"))
    try:
        outside = Path(tempfile.mkdtemp(prefix="proveit-outside-"))
        try:
            (outside / "secret.txt").write_text("secret", encoding="utf-8")
            os.symlink(str(outside / "secret.txt"), str(tmp / "link.txt"))
            return _refused(tmp, "link.txt")
        finally:
            import shutil
            shutil.rmtree(outside, ignore_errors=True)
    except (OSError, NotImplementedError):
        return True
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def _demo() -> int:
    demo = Path(tempfile.mkdtemp(prefix="proveit-demo-"))
    (demo / "README.md").write_text(
        "# Widget\n\nWidgets are fast.\n\n"
        "<!-- proveit: FILE_EXISTS README.md -->\n"
        "<!-- proveit: FILE_EXISTS docs/missing.md -->\n",
        encoding="utf-8",
    )
    (demo / "pyproject.toml").write_text('[project]\nname = "widget"\nversion = "1.0.0"\n',
                                         encoding="utf-8")
    parser = _build_parser()
    args = parser.parse_args(["scan", "--root", str(demo), "--no-ledger"])
    return _cmd_scan(args, echo_path=demo)


def _cmd_scan(args: argparse.Namespace, echo_path: Path | None = None) -> int:
    root = _root(args.root)
    config = load_config(root, args.config)
    findings, ledger = _scan(root, config)
    if echo_path is not None:
        print(f"demo repository: {echo_path}")
        print("Delete this line's claim from README.md to make the truth table all green.\n")
    if args.as_json:
        sys.stdout.write(findings_json(findings, args.root, config.to_dict()))
    else:
        sys.stdout.write(truth_table(findings, args.root))
    if not args.no_ledger:
        _write(root, ledger, False)
    return 0


def _cmd_gate(args: argparse.Namespace) -> int:
    root = _root(args.root)
    config = load_config(root, args.config)
    findings, ledger = _scan(root, config)
    failures = _gate_failures(findings, config, args.strict, args.require_verifiable)
    if args.as_json:
        sys.stdout.write(findings_json(findings, args.root, config.to_dict()))
    else:
        sys.stdout.write(truth_table(findings, args.root))
        c = counts(findings)
        bad = [f for f in findings if f.verdict == "CONTRADICTED"]
        print(f"gate: {len(failures)} failing, {len(bad)} contradicted, "
              f"{c['UNTESTABLE']} untestable, {c['SKIPPED']} skipped")
    if not args.no_ledger:
        _write(root, ledger, False)
    return 1 if failures else 0


def _cmd_drift(args: argparse.Namespace) -> int:
    root = _root(args.root)
    config = load_config(root, args.config)
    base = read_ledger(Path(args.base))
    if args.head:
        head = read_ledger(Path(args.head))
    else:
        _, head = _scan(root, config)
    result = compare(base, head)
    sys.stdout.write(drift_json(result) if args.as_json else drift_table(result))
    return 1 if result["regressions"] or result.get("degradations") else 0


def _cmd_verify(args: argparse.Namespace) -> int:
    root = _root(args.root)
    config = load_config(root, args.config)
    report = Path(args.report)
    if not report.is_file():
        raise CliError(f"not a file: {report}")
    claims = extract_report_claims(report)
    findings = evaluate_all(claims, root, config)
    sys.stdout.write(
        findings_json(findings, args.root, config.to_dict()) if args.as_json
        else truth_table(findings, args.root)
    )
    if args.gate:
        return 1 if any(f.verdict == "CONTRADICTED" for f in findings) else 0
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    root = _root(args.root)
    ledger = read_ledger(root / LEDGER_NAME)
    entry = find_claim(ledger, args.claim_id)
    if entry is None:
        raise CliError(f"claim not found: {args.claim_id}")
    sys.stdout.write(explain(entry))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            return _cmd_scan(args)
        if args.command == "gate":
            return _cmd_gate(args)
        if args.command == "drift":
            return _cmd_drift(args)
        if args.command == "verify":
            return _cmd_verify(args)
        if args.command == "explain":
            return _cmd_explain(args)
        if args.command == "version":
            print(__version__)
            return 0
        if args.command == "selftest":
            return _selftest(Path(".").resolve(), load_config(Path(".").resolve(), None))
        if args.command == "demo":
            return _demo()
        raise CliError(f"unknown command: {args.command}")
    except (CliError, LedgerError, ValueError, OSError) as exc:
        print(f"proveit: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

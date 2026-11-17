#!/usr/bin/env python3
"""Static audit. The boss runs this after every handoff.

Checks: third-party imports, forbidden execution primitives, deterministic output,
docs honesty, vendored skill provenance, agent cards, review rounds, golden transcript,
and the two live gates. Exits 1 on any finding.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "proveit"

STDLIB = {
    "__future__", "argparse", "ast", "contextlib", "dataclasses", "fcntl", "hashlib",
    "io", "json", "os", "pathlib", "re", "resource", "selectors", "shlex", "shutil",
    "signal", "stat", "subprocess", "sys", "tempfile", "time", "typing", "unittest",
    "urllib", "collections", "functools", "itertools", "textwrap", "zipfile",
}

FORBIDDEN = (
    (re.compile(r"shell\s*=\s*True"), "shell=True"),
    (re.compile(r"\bos\.system\s*\("), "os.system("),
    (re.compile(r"(?<![\w.])(?:eval|exec)\s*\("), "eval/exec("),
    (re.compile(r"\bsubprocess\.(?:call|run|check_output|check_call|Popen)\s*\(\s*['\"]"),
     "subprocess with a string command"),
)


def _fail(label: str, detail: str) -> None:
    print(f"[FAIL] {label}: {detail}")


def _ok(label: str, detail: str) -> None:
    print(f"[PASS] {label}: {detail}")


def check_imports() -> list[str]:
    problems = []
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                if name not in STDLIB and name != "proveit":
                    problems.append(f"{path.name}: third-party import {name}")
    return problems


def check_forbidden() -> list[str]:
    problems = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pattern, label in FORBIDDEN:
            for match in pattern.finditer(text):
                line = text[: match.start()].count("\n") + 1
                problems.append(f"{path.name}:{line}: {label}")
    return problems


def check_determinism() -> list[str]:
    problems = []
    for path in sorted(PACKAGE.glob("*.py")):
        if path.name == "sandbox.py":
            continue  # the sandbox is allowed to read the clock for its deadline
        text = path.read_text(encoding="utf-8")
        for token in ("datetime.now", "time.time()", "random.", "uuid.uuid4"):
            if token in text:
                problems.append(f"{path.name}: nondeterministic token {token}")
    return problems


def check_shell_in_cli() -> list[str]:
    """The CLI must never pass a shell string to a subprocess."""
    problems = []
    text = (PACKAGE / "cli.py").read_text(encoding="utf-8")
    if "shell=True" in text:
        problems.append("cli.py contains shell=True")
    return problems


def check_skills() -> list[str]:
    manifest_path = ROOT / ".skills" / "manifest.json"
    if not manifest_path.is_file():
        return ["missing .skills/manifest.json"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"unreadable skills manifest: {exc}"]
    problems = []
    skills = manifest.get("skills", [])
    if len(skills) < 20:
        problems.append(f"only {len(skills)} vendored skills")
    for entry in skills:
        name = entry.get("name", "")
        skill = ROOT / ".skills" / name / "SKILL.md"
        if not skill.is_file():
            problems.append(f"missing SKILL.md for {name}")
        elif not skill.read_text(encoding="utf-8").startswith("---"):
            problems.append(f"SKILL.md for {name} has no frontmatter")
        upstream = entry.get("upstream", "")
        if not upstream:
            problems.append(f"{name} has no upstream provenance")
    return problems


def check_agents() -> list[str]:
    cards = sorted((ROOT / "agents").glob("*.md"))
    if len(cards) < 9:
        return [f"only {len(cards)} agent cards"]
    problems = []
    for card in cards:
        text = card.read_text(encoding="utf-8")
        if "Defect triggers" not in text and card.name != "00-boss.md":
            problems.append(f"{card.name} has no defect triggers")
        if "Skills:" not in text:
            problems.append(f"{card.name} has no Skills line")
    return problems


def check_docs_honesty() -> list[str]:
    problems = []
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "first ever", "guaranteed stars", "guaranteed 105k", "kernel-enforced network off",
        "the first tool",
    ):
        if phrase.lower() in readme.lower():
            problems.append(f"README contains overclaim: {phrase}")
    cli_help = subprocess.run(
        [sys.executable, "-m", "proveit", "--help"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if cli_help.returncode != 0:
        problems.append("CLI --help failed")
    for command in ("scan", "gate", "drift", "verify", "explain", "selftest", "demo", "version"):
        if command not in cli_help.stdout:
            problems.append(f"CLI help omits documented command {command}")
    gate_help = subprocess.run(
        [sys.executable, "-m", "proveit", "gate", "--help"],
        cwd=ROOT, capture_output=True, text=True,
    )
    for flag in ("--json", "--strict", "--require-verifiable", "--no-ledger"):
        if flag not in readme or flag not in gate_help.stdout:
            problems.append(f"flag {flag} is not documented and implemented")
    return problems


def check_review_log() -> list[str]:
    path = ROOT / "docs" / "REVIEW_LOG.md"
    if not path.is_file():
        return ["missing docs/REVIEW_LOG.md"]
    text = path.read_text(encoding="utf-8")
    found = [int(r) for r in re.findall(r"^## Round (\d+)", text, re.MULTILINE)]
    if found[:8] != list(range(1, 9)) or len(found) < 8 or len(set(found)) != len(found):
        return [f"expected at least 8 distinct numbered rounds starting at 1, found {found}"]
    problems = []
    for n in found:
        block = re.search(
            rf"^## Round {n}.*?(?=^## Round |\Z)", text, re.MULTILINE | re.DOTALL
        )
        if not block:
            problems.append(f"round {n} missing")
            continue
        for marker in ("Command:", "Finding:", "Fix:", "Re-verification:"):
            if marker not in block.group(0):
                problems.append(f"round {n} missing {marker}")
    return problems


def check_golden() -> list[str]:
    path = ROOT / "tests" / "golden" / "transcript_v1.json"
    if not path.is_file():
        return ["missing golden transcript"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [f"golden transcript is not JSON: {exc}"]
    if not data.get("cases"):
        return ["golden transcript has no cases"]
    return []


def check_live() -> list[str]:
    problems = []
    commands = {
        "selftest": [sys.executable, "-m", "proveit", "selftest"],
        "own gate": [sys.executable, "-m", "proveit", "gate", "--root", str(ROOT),
                     "--no-ledger"],
        "unit tests": [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    }
    for label, argv in commands.items():
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
        if proc.returncode != 0:
            problems.append(f"{label} exited {proc.returncode}: "
                            f"{proc.stdout[-300:]} {proc.stderr[-300:]}")
    return problems


def main() -> int:
    checks = [
        ("imports", check_imports),
        ("forbidden primitives", check_forbidden),
        ("determinism", check_determinism),
        ("cli shell safety", check_shell_in_cli),
        ("vendored skills", check_skills),
        ("agent cards", check_agents),
        ("docs honesty", check_docs_honesty),
        ("review log", check_review_log),
        ("golden transcript", check_golden),
        ("live gates", check_live),
    ]
    total = 0
    for label, fn in checks:
        problems = fn()
        total += len(problems)
        if problems:
            for p in problems:
                _fail(label, p)
        else:
            _ok(label, "clean")
    print(f"AUDIT {'FAIL' if total else 'PASS'}  {len(checks)} checks, {total} findings")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())

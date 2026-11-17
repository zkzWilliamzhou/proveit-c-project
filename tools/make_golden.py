#!/usr/bin/env python3
"""Freeze the CLI surface into tests/golden/transcript_v1.json.

Run this once before an architectural refactor. After the refactor, run
`python3 tools/check_golden.py`; any byte difference is a behaviour change.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "sample_repo"
HANDOFF = ROOT / "tests" / "fixtures" / "agent_handoff.md"
OUT = ROOT / "tests" / "golden" / "transcript_v1.json"


def _run(argv, cwd):
    proc = subprocess.run(
        [sys.executable, "-m", "proveit", *argv],
        cwd=cwd, capture_output=True, text=True,
        env={
            "PYTHONPATH": str(ROOT),
            "PATH": os.environ.get("PATH", os.defpath),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        },
    )
    return proc.returncode, proc.stdout, proc.stderr


def _normalise(text, replacements):
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def _normalise_argv(argv, replacements):
    """Replace absolute build-machine paths in recorded arguments too.

    Without this the frozen transcript only matches when the repository sits at
    the exact path where it was generated. A delivered zip unpacked anywhere else
    would report a false behaviour change.
    """
    return [_normalise(str(a), replacements) for a in argv]


def main() -> int:
    cases = []
    replacements = [(str(FIXTURE.resolve()), "$FIXTURE"), (str(ROOT.resolve()), "$ROOT")]

    def record(name, argv, cwd=FIXTURE, extra_replacements=()):
        code, out, err = _run(argv, cwd)
        reps = [*replacements, *extra_replacements]
        cases.append(
            {
                "name": name,
                "argv": _normalise_argv(argv, reps),
                "exit_code": code,
                "stdout": _normalise(out, reps),
                "stderr": _normalise(err, reps),
            }
        )

    record("version", ["version"])
    record("selftest", ["selftest"], cwd=ROOT)
    record("scan-text", ["scan", "--root", str(FIXTURE), "--no-ledger"])
    record("scan-json", ["scan", "--root", str(FIXTURE), "--no-ledger", "--json"])
    record("gate", ["gate", "--root", str(FIXTURE), "--no-ledger"])
    record("gate-strict", ["gate", "--root", str(FIXTURE), "--no-ledger", "--strict"])
    record(
        "verify", ["verify", str(HANDOFF), "--root", str(FIXTURE), "--json"]
    )
    record("explain-missing", ["explain", "00000000000000000000", "--root", str(FIXTURE)])

    with tempfile.TemporaryDirectory(prefix="proveit-golden-") as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(FIXTURE, root)
        reps = [*replacements, (str(root.resolve()), "$GOLDEN_REPO")]
        code, out, err = _run(["scan", "--root", str(root)], root)
        cases.append({
            "name": "scan-with-ledger",
            "argv": ["scan", "--root", "$GOLDEN_REPO"],
            "exit_code": code,
            "stdout": _normalise(out, reps),
            "stderr": _normalise(err, reps),
        })
        base = Path(tmp) / "base.json"
        shutil.copyfile(root / "proveit.lock.json", base)
        cid = json.loads(base.read_text(encoding="utf-8"))["claims"][0]["id"]
        code, out, err = _run(["explain", cid, "--root", str(root)], root)
        cases.append({
            "name": "explain",
            "argv": ["explain", cid, "--root", "$GOLDEN_REPO"],
            "exit_code": code,
            "stdout": _normalise(out, reps),
            "stderr": _normalise(err, reps),
        })
        (root / "absent.md").write_text("now it exists\n", encoding="utf-8")
        code, out, err = _run(["scan", "--root", str(root)], root)
        cases.append({
            "name": "scan-after-change",
            "argv": ["scan", "--root", "$GOLDEN_REPO"],
            "exit_code": code,
            "stdout": _normalise(out, reps),
            "stderr": _normalise(err, reps),
        })
        code, out, err = _run(
            ["drift", "--root", str(root), "--base", str(base),
             "--head", str(root / "proveit.lock.json")], root
        )
        reps2 = [*reps, (str(base.resolve()), "$BASE_JSON")]
        cases.append({
            "name": "drift",
            "argv": ["drift", "--root", "$GOLDEN_REPO", "--base", "$BASE_JSON"],
            "exit_code": code,
            "stdout": _normalise(out, reps2),
            "stderr": _normalise(err, reps2),
        })
        code, out, err = _run(
            ["drift", "--root", str(root), "--base", str(base), "--json"], root
        )
        cases.append({
            "name": "drift-json",
            "argv": ["drift", "--root", "$GOLDEN_REPO", "--base", "$BASE_JSON", "--json"],
            "exit_code": code,
            "stdout": _normalise(out, reps2),
            "stderr": _normalise(err, reps2),
        })

    payload = {
        "schema": "proveit.golden.v1",
        "tool_version": "1.0.0",
        "frozen_before_refactor": True,
        "cases": cases,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"froze {len(cases)} cases -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

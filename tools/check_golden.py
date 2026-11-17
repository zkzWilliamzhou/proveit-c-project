#!/usr/bin/env python3
"""Compare the live CLI surface with the frozen golden transcript, byte for byte."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "tools" / "make_golden.py"
FROZEN = ROOT / "tests" / "golden" / "transcript_v1.json"


def main() -> int:
    if not FROZEN.is_file():
        print("CHECK_GOLDEN FAIL: frozen transcript is missing")
        return 1
    before = FROZEN.read_bytes()
    before_sha = hashlib.sha256(before).hexdigest()
    proc = subprocess.run(
        [sys.executable, str(GENERATOR)], cwd=ROOT, capture_output=True, text=True
    )
    if proc.returncode != 0:
        print(f"CHECK_GOLDEN FAIL: generator exited {proc.returncode}\n{proc.stderr}")
        FROZEN.write_bytes(before)
        return 1
    after = FROZEN.read_bytes()
    after_sha = hashlib.sha256(after).hexdigest()
    if before != after:
        import difflib

        diff = difflib.unified_diff(
            before.decode().splitlines(), after.decode().splitlines(),
            fromfile="frozen", tofile="live", lineterm="",
        )
        print("CHECK_GOLDEN FAIL: behaviour changed")
        print("\n".join(list(diff)[:60]))
        FROZEN.write_bytes(before)
        print("Frozen transcript restored. Fix the code or version the golden file.")
        return 1
    print(f"CHECK_GOLDEN PASS  sha256={before_sha}  bytes={len(before)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

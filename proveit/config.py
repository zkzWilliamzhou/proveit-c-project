"""Repository configuration. JSON only, so Python 3.10 needs no tomllib."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

CONFIG_NAME = "proveit.json"

DEFAULT_EXCLUDE_DIRS = (
    ".git",
    ".hg",
    ".svn",
    ".skills",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".mypy_cache",
    ".pytest_cache",
    "tests/fixtures",
)

DEFAULT_ALLOWED_EXECUTABLES = (
    "python3",
    "python",
    "echo",
    "printf",
    "cat",
    "head",
    "wc",
    "grep",
    "ls",
    "pwd",
    "true",
    "false",
    "git",
)


@dataclass
class Config:
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS
    allowed_executables: tuple[str, ...] = DEFAULT_ALLOWED_EXECUTABLES
    help_command: tuple[str, ...] = ("python3", "-m", "proveit", "--help")
    extra_claims: tuple[dict[str, Any], ...] = ()
    timeout_seconds: float = 5.0
    max_output_bytes: int = 65536
    workspace_budget_bytes: int = 8 * 1024 * 1024
    cpu_seconds: int = 5
    memory_bytes: int = 256 * 1024 * 1024
    doc_suffixes: tuple[str, ...] = (".md", ".markdown", ".rst")
    low_confidence_gate: bool = False
    require_verifiable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _tuple_of_str(value: Any, fallback: tuple[str, ...], label: str) -> tuple[str, ...]:
    if value is None:
        return fallback
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ValueError(f"config: {label} must be a list of strings")
    return tuple(value)


def _positive_number(value: Any, fallback: Any, label: str) -> Any:
    if value is None:
        return fallback
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"config: {label} must be a positive number")
    return value


def load_config(root: Path, explicit: str | None = None) -> Config:
    path = Path(explicit) if explicit else root / CONFIG_NAME
    if explicit and not path.is_absolute():
        path = root / path
    if not path.is_file():
        return Config()
    raw = path.read_text(encoding="utf-8")
    if len(raw) > 256 * 1024:
        raise ValueError("config: file too large")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("config: top level must be an object")
    c = Config()
    c.exclude_dirs = _tuple_of_str(data.get("exclude_dirs"), c.exclude_dirs, "exclude_dirs")
    c.allowed_executables = _tuple_of_str(
        data.get("allowed_executables"), c.allowed_executables, "allowed_executables"
    )
    c.help_command = _tuple_of_str(data.get("help_command"), c.help_command, "help_command")
    c.timeout_seconds = float(
        _positive_number(data.get("timeout_seconds"), c.timeout_seconds, "timeout_seconds")
    )
    c.max_output_bytes = int(
        _positive_number(data.get("max_output_bytes"), c.max_output_bytes, "max_output_bytes")
    )
    c.workspace_budget_bytes = int(
        _positive_number(
            data.get("workspace_budget_bytes"), c.workspace_budget_bytes, "workspace_budget_bytes"
        )
    )
    c.cpu_seconds = int(_positive_number(data.get("cpu_seconds"), c.cpu_seconds, "cpu_seconds"))
    c.memory_bytes = int(
        _positive_number(data.get("memory_bytes"), c.memory_bytes, "memory_bytes")
    )
    c.doc_suffixes = _tuple_of_str(data.get("doc_suffixes"), c.doc_suffixes, "doc_suffixes")
    c.low_confidence_gate = bool(data.get("low_confidence_gate", c.low_confidence_gate))
    c.require_verifiable = bool(data.get("require_verifiable", c.require_verifiable))
    extra = data.get("extra_claims", [])
    if not isinstance(extra, list):
        raise ValueError("config: extra_claims must be a list")
    cleaned = []
    for item in extra:
        if not isinstance(item, dict):
            raise ValueError("config: each extra_claims entry must be an object")
        kind = item.get("kind")
        args = item.get("args", [])
        if not isinstance(kind, str) or not isinstance(args, list) or not all(
            isinstance(a, str) for a in args
        ):
            raise ValueError("config: extra_claims entry needs string kind and args")
        cleaned.append({"kind": kind, "args": args})
    c.extra_claims = tuple(cleaned)
    if not c.help_command:
        raise ValueError("config: help_command must not be empty")
    return c

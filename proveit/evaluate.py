"""Adapter between ClaimSources and the CheckRunner.

The deep module is `checks.py`. This module owns only the seam: build a CheckContext,
call `checks.run`, and keep the workspace alive for a whole run. A new check kind is
registered in `checks.REGISTRY`; nothing here changes.
"""
from __future__ import annotations

from pathlib import Path

from . import checks
from .checks import CheckContext, _command_evidence  # re-export for the security tests
from .config import Config
from .model import Claim, Finding
from .sandbox import Workspace


def evaluate(claim: Claim, root: Path, workspace: Workspace, config: Config) -> Finding:
    return checks.run(claim, CheckContext(root, workspace, config))


def evaluate_all(claims: list[Claim], root: Path, config: Config,
                 workspace: Workspace | None = None) -> list[Finding]:
    if workspace is not None:
        return [evaluate(c, root, workspace, config) for c in claims]
    with Workspace(root, config) as ws:
        return [evaluate(c, root, ws, config) for c in claims]

"""Bounded execution inside a private workspace.

The sandbox is a stdlib sandbox: argv-only allowlisted processes, a copied workspace,
a scrubbed environment, wall-clock timeout, output caps and process-group kill. It is
NOT a kernel sandbox. See docs/SECURITY.md for the limit on network enforcement.
"""
from __future__ import annotations

import os
import selectors
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Config
from .policy import redact_bytes, resolve_executable, safe_rel_paths, scrub_env


@dataclass(frozen=True)
class RunResult:
    exit_code: int | None
    stdout: bytes
    stderr: bytes
    truncated: bool
    timed_out: bool
    error: str | None
    argv: list[str]

    @property
    def ok(self) -> bool:
        return self.error is None and not self.timed_out and not self.truncated


class Workspace:
    """A private copy of the repository, capped in size, with no symlinks."""

    def __init__(self, root: Path, config: Config):
        self.path = Path(tempfile.mkdtemp(prefix="proveit-ws-"))
        os.chmod(self.path, 0o700)
        self.copied = 0
        self.skipped = 0
        budget = config.workspace_budget_bytes
        for rel in safe_rel_paths(root, config):
            src = root / rel
            try:
                info = os.lstat(src)
                if not stat.S_ISREG(info.st_mode):
                    self.skipped += 1
                    continue
                if info.st_size > budget - self.copied:
                    self.skipped += 1
                    continue
                dst = self.path / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                os.chmod(dst, 0o600)
                self.copied += info.st_size
            except (OSError, ValueError):
                self.skipped += 1
        self.env = scrub_env(self.path)

    def close(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)

    def __enter__(self) -> "Workspace":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def _posix_limits(config: Config):
    def apply() -> None:
        import resource

        cpu = config.cpu_seconds
        mem = config.memory_bytes
        fsize = max(config.max_output_bytes, 4096)
        for res, value in (
            ("RLIMIT_CPU", (cpu, cpu + 1)),
            ("RLIMIT_AS", (mem, mem)),
            ("RLIMIT_FSIZE", (fsize, fsize)),
            ("RLIMIT_CORE", (0, 0)),
            ("RLIMIT_NPROC", (16, 16)),
        ):
            limit = getattr(resource, res, None)
            if limit is None:
                continue
            try:
                resource.setrlimit(limit, value)
            except (ValueError, OSError):
                pass
        os.umask(0o077)

    return apply if os.name == "posix" else None


def _kill_process_group(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _shown_argv(argv: list[str]) -> list[str]:
    return [redact_bytes(a.encode("utf-8", "replace")).decode("utf-8", "replace")
            for a in argv]


def _run_bounded_nonposix(resolved: list[str], shown: list[str], workspace: Workspace,
                          config: Config) -> RunResult:
    """Windows fallback. selectors cannot watch pipes there, so communicate() owns
    the timeout and we cap the buffers afterwards. The wall-clock deadline still holds.
    """
    kwargs: dict[str, Any] = {
        "cwd": str(workspace.path),
        "env": workspace.env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    }
    try:
        proc = subprocess.Popen(resolved, **kwargs)
    except (OSError, ValueError) as exc:
        return RunResult(None, b"", b"", False, False,
                         f"spawn failed: {type(exc).__name__}", shown)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=config.timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_group(proc)
        out, err = proc.communicate()
    cap = config.max_output_bytes
    truncated = len(out) > cap or len(err) > cap
    out, err = redact_bytes(out[:cap]), redact_bytes(err[:cap])
    if timed_out:
        return RunResult(proc.returncode, out, err, truncated, True,
                         "wall-clock timeout", shown)
    if truncated:
        return RunResult(proc.returncode, out, err, True, False,
                         "output cap exceeded", shown)
    return RunResult(proc.returncode, out, err, False, False, None, shown)


def run_bounded(argv: list[str], workspace: Workspace, config: Config) -> RunResult:
    # Redact BEFORE any early return. A refused executable must not leak its arguments
    # into the evidence record.
    shown = _shown_argv(argv)
    resolved = resolve_executable(argv, config)
    if resolved is None:
        return RunResult(None, b"", b"", False, False, "executable not allowlisted", shown)
    if os.name != "posix":
        return _run_bounded_nonposix(resolved, shown, workspace, config)
    kwargs: dict[str, Any] = {
        "cwd": str(workspace.path),
        "env": workspace.env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    kwargs["start_new_session"] = True
    kwargs["preexec_fn"] = _posix_limits(config)
    try:
        proc = subprocess.Popen(resolved, **kwargs)
    except (OSError, ValueError) as exc:
        return RunResult(None, b"", b"", False, False, f"spawn failed: {type(exc).__name__}", shown)

    pgid = None
    if os.name == "posix":
        try:
            pgid = os.getpgid(proc.pid)
        except (ProcessLookupError, PermissionError, OSError):
            pgid = None

    buffers: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ, "stdout")
    selector.register(proc.stderr, selectors.EVENT_READ, "stderr")
    truncated = False
    timed_out = False
    deadline = time.monotonic() + config.timeout_seconds
    cap = config.max_output_bytes
    try:
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            events = selector.select(min(remaining, 0.2))
            if not events:
                if proc.poll() is not None:
                    # The parent exited. An orphaned descendant may still hold the pipes
                    # open. Give buffered bytes one short chance, then stop waiting so a
                    # successful command is not misreported as a timeout.
                    events = selector.select(0.05)
                    if not events:
                        break
                else:
                    continue
            for key, _ in events:
                chunk = os.read(key.fileobj.fileno(), 4096)
                if not chunk:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                room = cap - len(buffers[key.data])
                if room <= 0:
                    truncated = True
                    break
                buffers[key.data].extend(chunk[:room])
                if len(chunk) > room:
                    truncated = True
                    break
            if truncated:
                break
    finally:
        selector.close()
        if truncated or timed_out:
            _kill_process_group(proc)
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            _kill_process_group(proc)
            proc.wait(timeout=1.0)
        # Reap the whole dedicated process group. Descendants that outlived their parent
        # must not survive with our pipes, our cwd and our environment.
        if pgid is not None and os.name == "posix":
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass
        for pipe in (proc.stdout, proc.stderr):
            if pipe and not pipe.closed:
                pipe.close()
    if timed_out:
        return RunResult(proc.returncode, bytes(buffers["stdout"]), bytes(buffers["stderr"]),
                         truncated, True, "wall-clock timeout", shown)
    if truncated:
        return RunResult(proc.returncode, bytes(buffers["stdout"]), bytes(buffers["stderr"]),
                         True, False, "output cap exceeded", shown)
    return RunResult(proc.returncode, bytes(buffers["stdout"]), bytes(buffers["stderr"]),
                     False, False, None, shown)

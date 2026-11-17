"""Security policy: executable allowlist, environment scrubbing, redaction, safe paths.

This module is deliberately boring. It is the seam between untrusted text and the OS.
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import sys
from pathlib import Path
from typing import Iterable

from .config import Config

REDACTED = "***REDACTED***"

# Anything that looks like a credential is removed from the child environment.
_SECRET_KEY = re.compile(
    r"(?i)(token|secret|password|passwd|api[_-]?key|access[_-]?key|credential|"
    r"private[_-]?key|auth|bearer|cookie|session|client[_-]?secret|aws_|gh[po]_|slack_)"
)
# Anything that can change how an interpreter starts up is removed too.
_HIJACK_KEYS = frozenset(
    {
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "PYTHONPATH",
        "PYTHONHOME",
        "PYTHONSTARTUP",
        "PYTHONINSPECT",
        "PYTHONWARNINGS",
        "NODE_OPTIONS",
        "PERL5LIB",
        "BASH_ENV",
        "ENV",
        "CDPATH",
        "IFS",
        "GLOBIGNORE",
        "SHELLOPTS",
        "PS4",
        "PROMPT_COMMAND",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "FTP_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "ftp_proxy",
    }
)
_SAFE_ENV_KEYS = frozenset({"LANG", "LC_ALL", "LC_CTYPE", "TERM"})

_SECRET_VALUE = re.compile(
    r"(?i)(?:"
    r"gh[pousr]_[A-Za-z0-9_]{16,}"
    r"|sk-[A-Za-z0-9_\-]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|(?:token|secret|password|passwd|api[_-]?key|access[_-]?key|credential)"
    r"\s*[:=]\s*['\"]?[^\s'\"<>]{6,}"
    r")"
)


class UnsafePath(ValueError):
    """A path that could leave the workspace or hide behind a symlink."""


def redact(text: str) -> str:
    """Remove credential-shaped material before anything is persisted or displayed."""
    return _SECRET_VALUE.sub(REDACTED, text)


def redact_bytes(data: bytes) -> bytes:
    try:
        return redact(data.decode("utf-8", "replace")).encode("utf-8")
    except Exception:  # pragma: no cover - defensive
        return b""


def scrub_env(workspace: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build a minimal environment. No credentials, no proxy, no interpreter hooks.

    PATH is fixed before resolution so a malicious PATH cannot redirect an allowlisted name.
    """
    fixed_path = os.defpath or "/usr/bin:/bin"
    env: dict[str, str] = {
        "PATH": fixed_path,
        "HOME": str(workspace),
        "TMPDIR": str(workspace),
        "USER": "proveit",
        "LOGNAME": "proveit",
        "SHELL": "/bin/sh",
        "NO_PROXY": "*",
        "no_proxy": "*",
    }
    for key in _SAFE_ENV_KEYS:
        value = os.environ.get(key)
        if value and len(value) < 256:
            env[key] = value
    if extra:
        for key, value in extra.items():
            if key in _HIJACK_KEYS or _SECRET_KEY.search(key):
                continue
            env[key] = value
    for key in list(env):
        if key in _HIJACK_KEYS or _SECRET_KEY.search(key):
            env.pop(key, None)
    return env


def resolve_executable(argv: list[str], config: Config) -> list[str] | None:
    """Return an absolute argv, or None when the executable is not on the allowlist.

    Resolution uses a fixed PATH and rejects names containing a separator. The child
    process therefore executes the resolved absolute path, not whatever PATH says later.
    """
    if not argv or not argv[0]:
        return None
    name = argv[0]
    if "/" in name or "\\" in name or "\x00" in name:
        return None
    if name not in config.allowed_executables:
        return None
    found = shutil.which(name, path=os.defpath or "/usr/bin:/bin")
    if not found:
        # A source-built Python often lives outside os.defpath (e.g. /usr/local/bin).
        # The interpreter running proveit is a trusted place to look, and it is still
        # an absolute path chosen by us, never by the child's PATH.
        trusted_dir = os.path.dirname(os.path.abspath(sys.executable))
        for candidate in (name, name + ".exe"):
            candidate_path = os.path.join(trusted_dir, candidate)
            if os.path.isfile(candidate_path) and os.access(candidate_path, os.X_OK):
                found = candidate_path
                break
    if not found:
        return None
    return [found, *argv[1:]]


def _no_follow() -> int:
    return getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


def resolve_safe(root: Path, rel: str) -> Path:
    """Validate a repository-relative path and refuse symlinks, `..` and absolute paths."""
    if not isinstance(rel, str) or not rel or "\x00" in rel or len(rel) > 4096:
        raise UnsafePath("invalid path")
    if "\\" in rel:
        raise UnsafePath("backslash in path")
    if rel.startswith("~") or re.match(r"^[A-Za-z]:", rel):
        raise UnsafePath("home or drive prefix")
    candidate_path = Path(rel)
    if candidate_path.is_absolute() or rel.startswith("/"):
        raise UnsafePath("absolute path")
    parts = [p for p in candidate_path.parts if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise UnsafePath("parent traversal")
    root_real = os.path.realpath(root)
    if not parts:
        return Path(root_real)  # "." means the repository root itself
    current = Path(root_real)
    for index, part in enumerate(parts):
        current = current / part
        try:
            info = os.lstat(current)
        except (FileNotFoundError, NotADirectoryError, PermissionError):
            # A missing component means the path is absent, not unsafe. Returning it
            # lets FILE_EXISTS give CONTRADICTED and NO_FILE give VERIFIED.
            return current
        if stat.S_ISLNK(info.st_mode):
            raise UnsafePath("symlink component")
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise UnsafePath("non-directory component")
    final_real = os.path.realpath(current)
    if os.path.commonpath([root_real, final_real]) != root_real:
        raise UnsafePath("path escapes repository")
    return current


def safe_stat(root: Path, rel: str) -> os.stat_result | None:
    try:
        target = resolve_safe(root, rel)
    except UnsafePath:
        return None
    fd = None
    try:
        fd = os.open(target, os.O_RDONLY | _no_follow())
        return os.fstat(fd)
    except (FileNotFoundError, NotADirectoryError, PermissionError, OSError):
        return None
    finally:
        if fd is not None:
            os.close(fd)


def safe_exists(root: Path, rel: str) -> bool:
    return safe_stat(root, rel) is not None


def safe_is_dir(root: Path, rel: str) -> bool:
    info = safe_stat(root, rel)
    return bool(info and stat.S_ISDIR(info.st_mode))


def safe_read_text(root: Path, rel: str, limit: int = 1024 * 1024) -> str:
    target = resolve_safe(root, rel)
    fd = os.open(target, os.O_RDONLY | _no_follow())
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise UnsafePath("not a regular file")
        if info.st_size > limit:
            raise UnsafePath("file too large to read")
        with os.fdopen(os.dup(fd), "rb") as handle:
            return handle.read(limit + 1).decode("utf-8", "replace")[:limit]
    finally:
        os.close(fd)


def safe_rel_paths(root: Path, config: Config) -> Iterable[str]:
    """Yield repository-relative file paths, skipping dangerous and bulky entries."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == ".":
            rel_dir = ""
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if not d.startswith(".")
            or d not in config.exclude_dirs
        ]
        dirnames[:] = [
            d
            for d in dirnames
            if os.path.join(rel_dir, d).replace(os.sep, "/") not in config.exclude_dirs
            and not os.path.islink(os.path.join(dirpath, d))
        ]
        for name in sorted(filenames):
            rel = os.path.join(rel_dir, name).replace(os.sep, "/") if rel_dir else name
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                continue
            yield rel


def tree_hash(root: Path, config: Config) -> str:
    """Content fingerprint of the scanned tree. Deterministic, no git required."""
    import hashlib

    digest = hashlib.sha256()
    for rel in safe_rel_paths(root, config):
        if rel.endswith(config.doc_suffixes) or rel in ("pyproject.toml", "proveit.json"):
            full = root / rel
            try:
                data = full.read_bytes()
            except OSError:
                continue
            digest.update(rel.encode("utf-8"))
            digest.update(b"\x00")
            digest.update(hashlib.sha256(data).hexdigest().encode("ascii"))
            digest.update(b"\x1e")
    return digest.hexdigest()[:20]

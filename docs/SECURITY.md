# Security model

proveit executes commands taken from files in a repository. Treat every Markdown file in scope as
untrusted input. This document states the controls and the limits. Read it before running proveit on
a repository you did not write.

## Controls

| Risk | Reference | Control in this codebase |
|---|---|---|
| Command injection (CWE-78) | owasp.org/www-community/attacks/Command_Injection | Claims are parsed with `shlex.split` into argv lists. `subprocess.Popen` receives a list. No `shell=True`, no `os.system`, no `eval`, no `exec`. |
| Executable hijack | CWE-426 | `resolve_executable` rejects names with separators, checks a fixed allowlist, resolves through a fixed `os.defpath`, and passes an absolute path to the child. |
| Path traversal (CWE-22) | cwe.mitre.org/data/definitions/22.html | `resolve_safe` rejects absolute paths, `..`, backslashes, NUL, oversized paths and any path whose `realpath` leaves the root. |
| Symlink escape (CWE-59) | cwe.mitre.org/data/definitions/59.html | Every path component is `lstat`-ed and a symlink raises `UnsafePath`. Reads use `O_NOFOLLOW` where available. The workspace copy skips symlinks, FIFOs, sockets and devices. |
| TOCTOU (CWE-367) | cwe.mitre.org/data/definitions/367.html | Path checks read the real tree once. Command checks run against a private copied workspace. We document the residual race between validation and use. |
| Credential leakage | OWASP Secrets Management | `scrub_env` removes credential-shaped keys, proxy variables, `LD_PRELOAD`, `PYTHONPATH` and interpreter hooks. `redact` strips token-shaped values before any output is hashed or stored. |
| Resource exhaustion | CWE-400 | Wall-clock timeout, output cap per stream, process-group `SIGKILL`, `RLIMIT_CPU`, `RLIMIT_AS`, `RLIMIT_FSIZE`, `RLIMIT_CORE`, `RLIMIT_NPROC`, `stdin=DEVNULL`, workspace size budget. |
| Ledger tampering | CWE-345 | `ledger_hash` covers the whole claims payload. Each claim carries an `evidence_hash`. `read_ledger` recomputes both. |
| Crash consistency / concurrency | Python `os.replace` docs | `write_ledger` writes a temp file, `fsync`s it, `os.replace`s it, `fsync`s the directory, all under `fcntl.flock`. Temp files use mode 0600. |
| Temp directory permissions | CWE-377 | Workspaces and ledger temp files are created with 0700 / 0600. |
| Supply chain | SLSA | Zero third-party imports. `tools/audit.py` checks the import graph every round. |

## Limits, stated plainly

1. **Network is not kernel-enforced off.** A stdlib Python process cannot stop a child from opening
   a socket. We scrub proxy variables and we never generate network-dependent checks, but a command
   on the allowlist could still reach the network if the host allows it. Use an OS sandbox
   (`bubblewrap`, `sandbox-exec`, a container, a network namespace) around proveit when that
   matters. An `IsolationProvider` seam exists for that adapter.
2. **The allowlist is a policy, not a confinement boundary.** A repo owner can widen
   `allowed_executables` in `proveit.json`. Do that only for repositories you trust.
3. **The workspace copy is bounded.** Large files get skipped, so a command that needs them may
   return a different result. `Workspace.skipped` counts them.
4. **Path checks still race.** Between `resolve_safe` and `os.open`, another process could swap a
   component. The tool does not claim atomicity against a hostile concurrent writer.
5. **The ledger is not signed.** Hashes detect ordinary editing. They do not establish authorship.
6. **Verdicts are not proofs.** `VERIFIED` means one bounded run agreed with the claim.

## Reporting

Open an issue with a reproducible claim line and the output of `python3 -m proveit selftest`.
Do not paste real credentials into an issue. See `CONTRIBUTING.md`.

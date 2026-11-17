# Agent 04: Security

Skills: `code-review`, `diagnosing-bugs`, `systematic-debugging`, `verification-before-completion`.
Output: `proveit/sandbox.py`, `proveit/policy.py`, `docs/SECURITY.md`, adversarial tests.

Hard rules: argv lists only, no `shell=True`; fixed executable allowlist; scrubbed child
environment with all credential-like keys removed; private temp workspace; wall-clock timeout;
output cap; process-group kill; POSIX rlimits behind a platform guard; symlink-safe path resolution;
secret redaction before any evidence is stored; atomic `os.replace` + `fsync` + `fcntl.flock` for
the ledger.

Disclosure rule: state plainly that stdlib cannot kernel-enforce "network off". Never generate a
network-dependent check by default. Never describe the sandbox as a container.

Defect triggers: an allowlist bypass, an unredacted token in the ledger, a path that can escape the
workspace with `..` or a symlink, a missing timeout.

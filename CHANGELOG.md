# Changelog

## 1.0.0 (2026-11-11)

- Claim extraction from `proveit:` directives, fenced blocks and three mechanical heuristics.
- Nine check kinds with four fail-closed verdicts.
- Bounded execution: argv allowlist, scrubbed environment, copied workspace, timeout, output caps,
  process-group kill, POSIX rlimits.
- `proveit.lock.json`: hashed claims, hashed evidence, atomic writes, exclusive lock, tamper
  detection on read.
- `drift` with stable claim identity, regressions and repairs.
- `verify` for AI agent final reports, with UNTESTABLE for unsupported completion statements.
- `scan`, `gate`, `explain`, `selftest`, `demo`, `version`, `--json`.
- GitHub Action, CI workflow, eleven review rounds and a behaviour-preserving architecture refactor.

# ADR-0002: Fail-closed verdicts

Status: accepted. Date: 2026-11-11.

## Context

A verification tool that prints VERIFIED when its own checker is broken is worse than no tool. The
closest prior art distinguishes PROVEN / FALSE / INCONCLUSIVE / UNTESTABLE. A harness failure must
never be counted as a pass, and it must be visible.

## Decision

Four verdicts: VERIFIED, CONTRADICTED, UNTESTABLE, SKIPPED.
- A check that ran and agreed gives VERIFIED.
- A check that ran and disagreed gives CONTRADICTED.
- A checker error, a timeout, an output-cap breach, an unparseable pattern, prose without an
  executable form, or an unknown check kind gives UNTESTABLE.
- A policy refusal, such as an executable off the allowlist, gives SKIPPED.
- Every verdict carries an evidence dict and an evidence hash.

`gate` fails on high-confidence CONTRADICTED findings. Heuristic contradictions need `--strict`.
`--require-verifiable` also fails on UNTESTABLE and SKIPPED.

## Consequences

- A repository with many prose claims will show many UNTESTABLE rows. That is the honest result.
- `selftest` asserts nine security and consistency properties so the fail-closed rules themselves
  stay verifiable.
- No verdict depends on a model's opinion, so runs are reproducible offline.

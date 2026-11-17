# Agent 03: Core implementation

Skills: `implement`, `implement-spec`, `tdd`, `writing-plans`.
Output: `proveit/*.py`.

Contract: standard library only. Four verdicts. Stable claim IDs from kind + normalised args +
source document, never line numbers. Every verdict carries evidence and an evidence hash. Harness
errors become UNTESTABLE. Heuristic claims are marked low-confidence.

Subcommands: `scan`, `gate`, `drift`, `verify`, `explain`, `version`, `selftest`, `demo`.
Deterministic output: no wall-clock in the truth table, JSON key order fixed, no colour by default.

Defect triggers: any new dependency, any state read from the clock that changes a verdict, any
verdict without evidence, any claim ID that changes when a line moves.

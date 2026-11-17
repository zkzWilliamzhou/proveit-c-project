# Agent 09: Architecture deepening

Skills: `improve-codebase-architecture`, `codebase-design`, `grilling`, `tdd`.
Output: `docs/REFACTOR_REPORT.md`, `docs/adr/0002-*.md`.

Precondition: at least eight review rounds are closed and the golden transcript is frozen.
Eleven were recorded in this build.

Process: explore hot spots from `git log` / change frequency, apply the deletion test, present
deepening candidates with before/after diagrams and recommendation strength, pick the top one,
grill its constraints, then implement behind a new seam. No interfaces are proposed before the
candidate is chosen.

Iron rule: **zero functional change**. Before touching code, capture the golden transcript, the full
JSON output of `scan`, `drift`, `verify` and `selftest`, plus every unit test result. After the
refactor, all must be byte-identical. Any diff in behaviour is a rejected handoff, even if the new
architecture is better.

Defect triggers: a regenerated golden file, a changed verdict, a changed exit code, a changed
JSON key, a changed claim ID.

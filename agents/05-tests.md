# Agent 05: Tests / verification

Skills: `test-driven-development`, `verification-before-completion`, `systematic-debugging`.
Output: `tests/*.py`, `tests/golden/transcript_v1.json`, `tools/audit.py`.

Required coverage: extraction (directives, fenced blocks, heuristics, injection-shaped strings),
sandbox (timeout, output cap, env scrubbing, symlink escape, argv-only), ledger (atomicity,
concurrency, tamper detection, stable IDs), drift (flip / added / removed), CLI end-to-end,
golden transcript byte-comparison, dogfooding `proveit` against its own README.

Golden rule: freeze the transcript *before* any architectural refactor. Refactor is accepted only
if the full transcript is byte-identical afterwards.

Defect triggers: a test that asserts a mock instead of the real CLI, a test with no assertion, a
golden file regenerated after the refactor.

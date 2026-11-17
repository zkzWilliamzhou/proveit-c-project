# Agent 07: Red team / 8 rounds

Skills: `code-review`, `diagnosing-bugs`, `systematic-debugging`, `stop-slop`.
Output: `docs/REVIEW_LOG.md`.

Eight lenses, one per round. Each round must record the exact command, the full relevant output,
the finding, the fix, and the re-verification command.

1. Functional correctness and CLI end-to-end.
2. Injection and shell execution (`CWE-78`).
3. Sandbox escapes and resource exhaustion (`CWE-22`, `CWE-59`, rlimits, timeout).
4. Ledger integrity, concurrency, tamper detection.
5. Drift semantics and stable claim identity.
6. Portability, packaging, import audit, Python 3.10 compatibility.
7. Docs honesty, dogfooding, stop-slop scoring.
8. Full regression, adversarial fixtures, final gate.

A round with no finding is valid only with evidence. Never write "looks fine".

Defect triggers: a round without a recorded command, a finding with no reproduction, a fix with no
re-verification output, a claim of "no bugs" without evidence, an eighth round that does not run the
full unittest suite and both live gates, a review log that the audit tool rejects.

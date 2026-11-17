# Novelty: what exists, what does not, what we claim

Verdict: **MODERATE**. proveit is a new combination, not a new primitive. Written after four
research passes, the closest of which tried to kill the idea. Sources in `research/`:
`01-prior-art-command-undo.md`, `02-star-dynamics-and-demand.md`,
`03-prior-art-proveit.md`, `04-security-checklist.md`.

## Idea we killed first

"Run any command, then undo exactly what it did" looked like the obvious product. Research killed
it. Unco shipped `record` / `undo` / `redo` via `LD_PRELOAD` in 2014/2015 and stopped in 2019.
Claude Code checkpoints, Cursor Restore Checkpoint, `doover`, `oops`, `stepback`, `undo-cli`,
`edo` and `backstep` cover the rest of the space. Concept novelty: WEAK. We did not build it.

## Prior art for proveit

| Layer | Projects | What they cover | What they leave open |
|---|---|---|---|
| Executable docs | `doctest`, `pytest-codeblocks`, `shelldoc`, `mdbook test`, `sphinx.ext.doctest`, `markdown-exec`, rustdoc doctests | Run fenced code blocks and compare output | No versioned ledger, no drift, no agent report |
| Doc drift | repowise `doc-drift`, docopt2, lychee, Vale, markdownlint, docdiff | Compare references, links, flags and signatures against the tree | A stale reference is a risk signal, not a falsification |
| Claim verification | The Lie Detector (closest single threat) | Extract README claims, run a sandboxed pytest harness twice, emit PROVEN/FALSE/INCONCLUSIVE/UNTESTABLE and a SHA-256 receipt | No cross-commit ledger, no claim drift, no agent report input |
| Agent handoff verification | dunstan, skeptic-agent | Cross-check handback claims against PR/CI records; replay head/base evidence and audit test tampering | No automatic claim-to-check synthesis, no truth ledger |
| Honest completion | verification-before-completion (superpowers) | Require fresh command output before a success claim | A workflow rule, not a program |

The closest single threat scores 0.83/1.00 on a six-feature comparison. Its repository and star
count could not be reliably verified during research, so this document does not claim it is absent.
It claims the research could not confirm it and that its published description lacks a ledger,
drift and agent reports.

## Remaining defensible core

1. **Stable claim identity.** A claim ID derives from kind, normalised arguments and source
   document. Line numbers never enter it. This is what makes history possible.
2. **Versioned claim ledger.** `proveit.lock.json` records verdicts and evidence hashes per tree
   fingerprint, with atomic writes, an exclusive lock and tamper detection on read.
3. **Verdict drift.** `drift` reports `VERIFIED -> CONTRADICTED` regressions between two tree
   states. No comparable command was found.
4. **Agent report falsification.** `verify` turns an agent's final report into re-runnable checks
   and marks unsupported completion statements `UNTESTABLE`.
5. **Fully offline determinism.** No LLM call, no network check, no model drift between runs.

## What we do not claim

- We do not claim proveit is the first tool to execute README examples.
- We do not claim it understands natural language.
- We do not claim a kernel-enforced sandbox.
- We do not claim any star count, growth rate or adoption number.
- We do not claim no other tool in the world combines these features. We claim our research did not
  find one, and we publish the closest threats so readers can check for themselves.

## Hard engineering problems we accept

Prose-to-oracle synthesis, strict network isolation in stdlib, verdict semantics for harness
errors, claim identity across edits, and receipt authenticity without signing. Each has a documented
position in `docs/ARCHITECTURE.md` and `docs/SECURITY.md`.

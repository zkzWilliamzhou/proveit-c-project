# Plan: build `proveit` under a strict multi-agent workflow

Owner / boss: the main agent. No agent's self-report counts as evidence. Every handoff is verified
by running a command and reading its full output (`verification-before-completion`). A failing or
faked handoff goes back to the same agent with a concrete defect list. This document is the contract;
`docs/REVIEW_LOG.md` records whether it was honoured.

## Product contract (frozen before coding)

| Item | Decision |
|---|---|
| Name | `proveit` |
| One-liner | Your docs, commits and agents make claims. proveit checks them against reality. |
| Runtime | Python 3.10+, standard library only, no install-time dependencies |
| Novel core | stable claim identity + versioned claim ledger + cross-commit verdict drift + falsification of AI agent final reports, fully offline and deterministic |
| Verdicts | VERIFIED, CONTRADICTED, UNTESTABLE, SKIPPED (fail-closed) |
| Explicitly not | LLM claim extraction, kernel-enforced network isolation, remote truth, star guarantees |
| Interfaces | `scan`, `gate`, `drift`, `verify`, `explain`, `version`, `selftest`, `demo` |
| Outputs | human truth table, `--json`, `proveit.lock.json`, drift table, CI exit codes |

## Workflow

```
[00 boss]  ── approves contract, rejects faked work
   │
   ├─ 01 novelty      → prior-art verdict, kill criteria
   ├─ 02 architect    → module seams, GLOSSARY, ADRs
   ├─ 03 core         → extract / evaluate / ledger / drift / CLI
   ├─ 04 security     → sandbox, allowlist, redaction, atomic writes
   ├─ 05 tests        → unit + golden transcript + adversarial tests
   ├─ 06 docs         → README (stop-slop), CI, Action, examples
   ├─ 07 release      → packaging, selftest, zip manifest
   ├─ 08 redteam      → at least 8 review rounds (11 recorded), each with a distinct lens
   └─ 09 refactor     → deepen the architecture, prove zero behaviour change
```

Each agent has a card in `agents/`. Handoffs are files on disk, not claims in chat. The boss runs
`tools/audit.py` and `python3 -m unittest discover -s tests -v` after every handoff.

## Strict acceptance rules (boss enforces these)

1. Evidence before assertions. A handoff with no command output is rejected.
2. No `shell=True` anywhere. No `eval`, no `exec` of extracted text.
3. Every subprocess uses an argv list, an allowlisted executable, a scrubbed environment, a
   timeout, an output cap and a process-group kill.
4. Every verdict carries evidence. A checker error is UNTESTABLE, never VERIFIED.
5. The ledger is written atomically under an exclusive lock and is verified on read.
6. `drift` must use stable claim IDs; line-number changes must not create new claims.
7. Docs must not claim novelty or stars that the research does not support. `proveit` must pass
   `proveit gate` against its own README.
8. Zero third-party imports. `import` audit runs every round.
9. The golden transcript is frozen before refactoring and must be byte-identical after it.
10. Eight review rounds, each with a named lens, a real command, a real finding and a real fix.
    A round with no finding must still show the command and the evidence that nothing was found.

## Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 | Skills installed | 20 vendored SKILL.md files with provenance manifest |
| M2 | Research + brainstorm | 4 research reports, brainstorming record, novelty verdict |
| M3 | Plan + agents + workflow | this file, 10 agent cards, GLOSSARY, ADRs |
| M4 | Core implementation | all CLI subcommands work on a fixture repo |
| M5 | Tests | unit + e2e + golden transcript, all green |
| M6 | Docs + CI + Action | README, SECURITY, workflows, action.yml, examples |
| M7 | at least 8 review rounds (11 recorded) | REVIEW_LOG with evidence for each round |
| M8 | Architecture deepening | REFACTOR_REPORT with identical golden transcript |
| M9 | Delivery | zip, selftest, manifest |

## Star plan (ambition, not promise)

Evidence in `star_dynamics_research.md` puts a new project's chance of 100k+ stars below 1%. The
ladder is 100 → 500 → 1k → 5k stars, each validated by independent installs, issues and
contributions. Growth levers that are actually reproducible: one-line value proposition, zero-config
single command, a 20-second GIF showing a README claim turning CONTRADICTED, an honest failure
example, a CI badge, and a model-neutral stance that works with any agent. See `docs/STAR_PLAN.md`.

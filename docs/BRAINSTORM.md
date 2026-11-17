# Brainstorming + self-grilling record

Method: `brainstorming` (obra/superpowers), `grilling` and `grill-me` (mattpocock/skills),
`discernment-nudge` (anthropics/skills). I ran the design tree against myself, three rounds of the
frontier, and kept the recommended answer only where the evidence supported it. Facts came from
`novelty_research.md`, `novelty_research_proveit.md`, `star_dynamics_research.md` and
`security_research.md` in the research bundle. Nothing here was invented to make an idea look good.

## What the request actually asks for

Build a program that does something the world does not already have, that changes something real,
and that could plausibly pass 105k GitHub stars. Then run a strict multi-agent workflow, review it
at least eight times for bugs and unsafe parts, refactor the architecture with
`improve-codebase-architecture`, and prove that refactor changed no behaviour. Give a zip.

Two constraints in that request are not deliverables. I can write a program and prove what it does.
I cannot make GitHub users click a star, and I cannot prove a negative about every program ever
written. Both are recorded as limits, not spun into promises.

## Round 1: the frontier: what kind of thing is this?

**Q1: What pain is worth solving in 2026?** Recommended answer: the gap between what software
*claims* and what software *does*. Evidence: public incidents where an agent deleted a production
database, overwrote files, or destroyed infrastructure; a 203-person non-probability survey in which
61% of respondents said they still miss at least one class of agent action even when reviewing
carefully, and more than half asked for agents to be bounded, observable and reversible. Chosen.

**Q2: Is "undo any shell command" the right product?** Recommended answer: no. The adversarial
research killed it. Unco (2014/2015, last commit 2019) already shipped `record/undo/redo` via
`LD_PRELOAD`. `doover`, `oops`, `stepback`, `undo-cli`, `edo`, `backstep` and Claude Code checkpoints
occupy the rest of the space. Concept novelty: WEAK. Engineering novelty: MODERATE. Rejected as the
main product. Reused as a lesson: crowded namespaces destroy a launch before the code matters.

**Q3: What about a million-star resource list?** Recommended answer: no. Resource lists (awesome,
public-apis, roadmap) do cross 100k stars, but they need a contribution flywheel that a brand-new
single-maintainer repo does not have. Chasing the number would produce a list, not a program.

**Q4: What is the anti-goal?** Recommended answer: a tool that *judges* prose with a model and
prints a confident VERIFIED. If the oracle is a guess, the truth table is theatre. This is the
failure mode the whole design must avoid.

## Round 2: what is actually unoccupied?

Five candidate products, scored against the research. Score is 1-5 on novelty, usefulness,
demo-ability, buildability in a single session, and honesty of the claim.

| # | Candidate | Novelty | Use | Demo | Build | Honest | Total |
|---|---|---:|---:|---:|---:|---:|---:|
| A | Universal command undo (`unco` style) | 1 | 5 | 5 | 2 | 2 | 15 |
| B | Intent-contract firewall for agents | 3 | 5 | 4 | 2 | 3 | 17 |
| C | File provenance ledger ("which command made this") | 2 | 4 | 3 | 2 | 3 | 14 |
| D | Doc-rot linter comparing `--help` to docs | 2 | 4 | 3 | 4 | 4 | 17 |
| E | **Falsification ledger for software claims** | 4 | 5 | 5 | 4 | 4 | **22** |

E wins. It is the only candidate whose *output* is evidence rather than an opinion, and it is the
only one that can verify its own README.

**Q5: Doesn't `doctest` / `pytest-codeblocks` / `mdbook test` already do this?** Recommended
answer: partly, and that is a threat, not a refutation. Those tools execute fenced code blocks.
None of them keeps a versioned claim ledger, none computes verdict drift between commits, and none
treats an AI agent's final report as an input to be falsified. Closest single threat found: *The
Lie Detector*, which extracts README claims, runs a sandboxed pytest harness twice, emits
PROVEN/FALSE/INCONCLUSIVE/UNTESTABLE and a SHA-256 receipt. Its repository and stars could not be
reliably verified, so I do not claim it does not exist; I claim the research could not confirm it.
Remaining defensible gap: cross-commit claim identity + drift + agent-report falsification + fully
offline deterministic extraction with no LLM in the loop.

**Q6: Verdict on novelty?** Recommended answer: **MODERATE**. Combination novelty, not primitive
novelty. Any README that says "the first tool ever to..." would be a lie, so it will not say that.
This is the honest answer to "not exist in the world already": no single tool was found that does
the whole thing; several tools do each piece.

**Q7: Can we honestly promise 105k stars?** Recommended answer: no. Public ~100k-star repos number
around 20 out of millions. The evidence-based base rate for a new single-maintainer project is
below 1%. The repo will carry a 100 / 500 / 1k / 5k ladder and a documented go-to-market plan.
105k stays the ambition, not a guarantee.

## Round 3: the shape of the thing

**Q8: How do claims become checks without an LLM?** Recommended answer: they do not, in general.
So the tool refuses to pretend. It accepts *explicit* falsifiable assertions (`proveit:` directives
and `proveit` fenced blocks), plus a small set of deterministic heuristic claims (a documented
`--flag`, a referenced path, a stated version). Free prose becomes UNTESTABLE with a reason. A
harness error also becomes UNTESTABLE. Nothing becomes VERIFIED unless a real check ran.

**Q9: What is a verdict?** Recommended answer: VERIFIED, CONTRADICTED, UNTESTABLE, SKIPPED.
Four states, fail-closed. UNTESTABLE is never counted as a pass. A broken checker is never
silently upgraded to a pass.

**Q10: What makes a claim the *same* claim tomorrow?** Recommended answer: a stable ID derived
from kind + normalised arguments + source document, never from a line number. Move a paragraph and
the ledger keeps its history. This is the piece that makes `drift` possible, and it is the piece
the closest prior art lacks.

**Q11: What is the safe execution boundary?** Recommended answer: argv lists only, never
`shell=True`; a fixed allowlist of interpreters; a scrubbed environment; a private temp workspace;
no credentials in the child environment; wall-clock timeout; output cap; process-group kill;
POSIX rlimits where available; symlink-safe path resolution with `O_NOFOLLOW` semantics; atomic,
locked ledger writes. And an honest SECURITY.md that says a pure-stdlib sandbox is not a kernel
sandbox: network is not kernel-enforced off, so network-dependent claims are never generated.

**Q12: What does it verify about *agents*?** Recommended answer: it re-runs the command the agent
says it ran, checks the files the agent says it created, and marks every unsupported completion
claim UNTESTABLE. That is exactly the "strict boss" behaviour this project was built under. The
tool dogfoods its own construction.

**Q13: What would make it useless?** Recommended answer: false positives. If `proveit` shouts
CONTRADICTED at a correct README, people delete it in a day. Mitigations: heuristic claims are
marked low-confidence and excluded from the default gate; every verdict carries its evidence and
the exact command; `explain` shows the check; the CI gate fails only on high-confidence
CONTRADICTED results unless `--strict` is set.

**Q14: What is deliberately out of scope?** Recommended answer: natural-language understanding,
kernel-level isolation, remote/network truth, semantic understanding of code, signing, and any
claim about GitHub stars. Out of scope is written down so it cannot be quietly faked later.

## Decision

Build `proveit`: a zero-dependency Python CLI that extracts falsifiable claims from docs and agent
reports, falsifies them in a bounded sandbox, prints a truth table, and keeps a versioned claim
ledger so `drift` can show exactly when documentation started lying.

One-liner: **Your docs, commits and agents make claims. proveit checks them against reality.**

# Star plan: 105k as ambition, never as a promise

`research/02-star-dynamics-and-demand.md` reviewed 18 repositories above roughly 100k stars in a
2026 Q4 public snapshot. Five are resource or learning lists, seven are frameworks or runtimes, four are single
tools. Later projects crossed the line faster, and Bun sat near 96.3k in the same snapshot, which
shows the threshold can also stall.

A new single-maintainer CLI cannot buy the things that produced those numbers: a platform shift, an
existing distribution network, a decade of plugins. The research puts the base rate for reaching
100k stars below 1%. Any README that promises 105k would be claiming a third-party platform event.
This repo does not make that claim.

## Ladder

| Stage | Evidence that the product works |
|---|---|
| 100 stars | 20 independent installs, 3 issues from people outside the project |
| 500 stars | A CI integration in a repository the author does not own |
| 1k stars | A contributor adds a check kind, a user reports a real caught lie |
| 5k stars | Adoption by an agent framework, a maintained integration list |

Each stage needs usage evidence. Star count alone measures bookmarks.

## Reproducible levers

1. One-line value proposition: "Your docs, commits and agents make claims. proveit checks them
   against reality."
2. One command to try it, with no install step: `python3 -m proveit demo`.
3. A 20-second recording that shows a README claim turning `CONTRADICTED`, then the fix, then
   `drift` showing the repair. Include a failure case, because a demo with only happy paths attracts
   the wrong expectations.
4. A CI badge and a drop-in GitHub Action.
5. Model-neutral positioning. proveit verifies any agent's report, so it competes with no agent
   vendor and works with all of them.
6. Honest boundaries published on the front page. Security researchers trust a tool that names its
   limits before they find them.

## What caps the ceiling

- `UNTESTABLE` is the honest default for prose. Some users want a tool that judges everything.
  proveit will disappoint them, and that is correct.
- Heuristic claims create noise. `--strict` exists for people who want it, and the default gate
  ignores them.
- The sandbox has real limits. Users who need kernel isolation must bring their own.
- Documentation testing is an established category. The ledger and drift are the wedge.

## First 1k stars playbook

Ship `selftest`, a short GIF, five copy-paste CI snippets (GitHub Actions, GitLab CI, pre-commit,
Makefile, agent handoff), and a `good first issue` set for new check kinds. Answer every issue with
command output. Do not open a translation flywheel before the check kinds stabilise.

# Research bundle

Four evidence reports produced before any code was written. They are the source for
`docs/NOVELTY.md`, `docs/STAR_PLAN.md`, `docs/SECURITY.md` and `docs/BRAINSTORM.md`.

| File | Question it answers | Verdict |
|---|---|---|
| `01-prior-art-command-undo.md` | Is "undo any shell command" new? | Concept novelty WEAK. Idea killed. |
| `02-star-dynamics-and-demand.md` | What reaches 100k stars, and is agent damage real? | Base rate below 1%. 105k is an ambition. |
| `03-prior-art-proveit.md` | Does a falsification ledger already exist? | Novelty MODERATE. Closest threat scored 0.83/1.00. |
| `04-security-checklist.md` | What can go wrong when you execute untrusted docs? | 15 ranked controls, each with a mitigation and a test. |

Figures and CSVs in `figures/` were copied from the researchers' output directories. Absolute
paths in the original Markdown were rewritten to relative links so the reports open offline.

Two caveats the reports state themselves: star counts and milestone years came from public
snapshots with different capture dates, and the incident sample is non-random. Neither supports a
population-level rate. The closest single prior art for `proveit` could not be reliably located as
a repository, so `docs/NOVELTY.md` says "not confirmed", not "does not exist".

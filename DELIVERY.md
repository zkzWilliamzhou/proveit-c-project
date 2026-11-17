# Delivery manifest — proveit 1.0.0

Date: 2026-11-12. Archive root: `proveit-1.0.0/`.

## What this is

`proveit` is a zero-dependency Python 3.10+ CLI that extracts falsifiable assertions from Markdown
and AI agent reports, falsifies them in a bounded sandbox, prints a truth table, and keeps a
versioned claim ledger so `drift` shows when a statement turned from true to false.

One-liner: **Your docs, commits and agents make claims. proveit checks them against reality.**

Quick start, from the archive root:

```sh
python3 -m proveit demo
python3 -m proveit selftest
python3 -m proveit gate --root .
```

## Final verification, run in this order

| Command | Result |
|---|---|
| `python3 -m compileall -q proveit tests` | exit 0 |
| `python3 -m unittest discover -s tests -v` | **119 tests, OK** |
| `python3 tools/check_golden.py` | `CHECK_GOLDEN PASS sha256=746692e1c8ee529500b9dd9983e20b0fda9ba7e311186b9f83e1d4b84505c855 bytes=21043` |
| `python3 tools/audit.py` | `AUDIT PASS 10 checks, 0 findings` |
| `python3 -m proveit selftest` | `SELFTEST 9/9` |
| `python3 -m proveit gate --root . --no-ledger` | exit 0, 0 failing, 0 untestable |
| `python3 -m pip wheel --no-deps --no-build-isolation .` | `proveit-1.0.0-py3-none-any.whl` |

The golden transcript covers 13 CLI cases (scan, gate, drift, verify, explain, selftest, version,
both text and JSON, with and without a ledger). It was frozen before the architecture refactor and
is byte-identical afterwards. Eleven review rounds are recorded in `docs/REVIEW_LOG.md`, each with
the exact command, the finding, the fix and the re-verification output. Round 11 re-froze the
transcript to make it path-independent, so the hash above is the delivered one; `docs/REFACTOR_REPORT.md`
quotes the earlier hash that proved the refactor. The 13 cases record the same exit codes, stdout
and stderr.

`SHA256SUMS.txt` lists a SHA-256 for every file in the archive except itself. Verify it with:

```sh
cd proveit-1.0.0 && sha256sum -c SHA256SUMS.txt
```

## What is in the archive

| Path | Contents |
|---|---|
| `proveit/` | 14 Python modules, standard library only |
| `tests/` | 119 tests, adversarial fixtures, `tests/golden/transcript_v1.json` |
| `tools/` | `audit.py`, `make_golden.py`, `check_golden.py` |
| `docs/` | brainstorm, plan, novelty, security, star plan, architecture, 3 ADRs, 10-round review log, refactor report, self-contained HTML architecture review |
| `agents/` | 10 specialist agent cards and the strict boss contract |
| `.skills/` | 20 upstream `SKILL.md` files with `manifest.json` provenance, fetched from GitHub |
| `research/` | 4 evidence reports plus 12 figures and CSVs, with links rewritten to open offline |
| `.github/workflows/ci.yml`, `action.yml` | CI gate and composite GitHub Action |
| `examples/` | a sample repo with one true and one false claim |
| `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `LICENSE`, `GLOSSARY.md`, `docs/SECURITY.md` | project docs |
| `pyproject.toml`, `setup.cfg`, `proveit.json`, `.gitignore` | packaging and configuration |
| `DELIVERY.md`, `SHA256SUMS.txt` | this manifest and the checksum list |

Upstream skill sources: `anthropics/skills`, `mattpocock/skills`, `obra/superpowers`,
`vercel-labs/agent-skills`, `vercel-labs/skills`, `hardikpandya/stop-slop`. `git clone` returned 403
in this environment; the files came from codeload tarballs and `raw.githubusercontent.com`.
`.skills/manifest.json` records each file's upstream path. Licenses belong to their owners.

## Workflow that produced this

`docs/BRAINSTORM.md` records three rounds of self-grilling. `docs/PLAN.md` is the frozen contract.
`agents/00-boss.md` is the manager rule: no agent self-report counts, every handoff needs command
output, and weak work goes back with a defect list. `docs/REVIEW_LOG.md` is the record of eleven rounds
where that rule was applied. `docs/REFACTOR_REPORT.md` is the `improve-codebase-architecture` pass:
it deepened the CheckRunner from a 205-line dispatcher into `checks.py` behind a registry seam, and
proved zero functional change against the frozen transcript.

## Honest limits

- **Novelty: MODERATE.** `research/01-prior-art-command-undo.md` killed the first idea (command
  undo) because Unco and several 2024-2026 tools already occupy it. `research/03-prior-art-proveit.md`
  found the closest single threat at 0.83/1.00 on six features. No single tool was found combining
  claim extraction, sandbox falsification, a versioned ledger, drift and agent-report verification,
  but pieces of it exist. No "first ever" claim is made.
- **105k stars is an ambition, not a promise.** `research/02-star-dynamics-and-demand.md` puts the
  base rate for a new single-maintainer project below 1%. `docs/STAR_PLAN.md` uses a 100 / 500 /
  1k / 5k ladder instead. Star counts are a third-party platform event.
- **The sandbox is stdlib, not a kernel boundary.** Network is not kernel-enforced off, so proveit
  never generates network-dependent checks. `docs/SECURITY.md` lists the controls and the residual
  races.
- **Free prose stays UNTESTABLE.** proveit uses no LLM. A statement without an executable form is
  never judged VERIFIED.
- **The ledger is hashed, not signed.** Hashes detect ordinary editing, not authorship.
- Research star counts and milestone years came from public snapshots with different capture dates.
  The agent-incident sample is non-random. Neither supports a population-level rate.

## Verification from the extracted archive

After unpacking, run the seven commands in the table above from `proveit-1.0.0/`. Every one must
match. If `check_golden.py` reports a diff, the code no longer does what this manifest says.

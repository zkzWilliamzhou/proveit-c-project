# proveit

Your docs, commits and agents make claims. proveit checks them against reality.

`proveit` reads falsifiable assertions out of Markdown, runs each one in a bounded sandbox, prints a
truth table, and keeps a versioned ledger. Point `drift` at two ledgers and you see the exact claim
that turned from true to false between two commits.

```console
$ python3 -m proveit scan
proveit truth table
root: .

CLAIM ID              VERDICT        KIND        DETAIL
--------------------  -------------  ----------  ----------------------------------------------
9a6363802d59538c3635  VERIFIED       FILE_EXIST  path exists: README.md
0d985f5732ac53c1942f  CONTRADICTED   FILE_EXIST  path is missing: docs/missing.md

2 claims  VERIFIED=1 CONTRADICTED=1 UNTESTABLE=0 SKIPPED=0
```

The contradiction above is the point. A README that says `docs/missing.md` exists starts lying the
moment somebody deletes that file. proveit catches it in CI.

## Install

Python 3.10 or newer. Standard library only.

```sh
git clone https://github.com/proveit/proveit && cd proveit
python3 -m proveit selftest
```

Or install the console script:

```sh
python3 -m pip install -e .
proveit selftest
```

## Write a claim

Add an HTML comment to any Markdown file:

```markdown
<!-- proveit: FILE_EXISTS README.md -->
<!-- proveit: FILE_CONTAINS README.md "proveit checks them against reality" -->
<!-- proveit: CLI_FLAG --json -->
<!-- proveit: CMD_EXIT 0 python3 -m proveit version -->
<!-- proveit: NO_FILE does-not-exist.txt -->
```

Group several assertions in a fenced block:

````markdown
```proveit
FILE_EXISTS docs/PLAN.md
VERSION_EQ 1.0.0
CMD_OUTPUT "1\.0\.0" python3 -m proveit version
```
````

proveit also extracts three mechanical heuristics from prose: `--flags`, version strings such as
`1.0.0`, and paths such as `docs/PLAN.md`. It marks those `heuristic`. The default CI gate ignores
heuristic contradictions, since a doc that mentions an example path is not a promise. Use
`--strict` to include them.

## Check kinds

| Kind | Arguments | What it proves |
|---|---|---|
| `FILE_EXISTS` | path | A repository path exists |
| `NO_FILE` | path | A repository path is absent |
| `DIR_EXISTS` | path | A directory exists |
| `FILE_CONTAINS` | path, text | A file contains exact text |
| `VERSION_EQ` | version | `pyproject.toml` declares this version |
| `CLI_FLAG` | flag | The configured help command prints this flag |
| `CMD_EXIT` | exit code, argv | A command returns this exit code |
| `CMD_OUTPUT` | regex, argv | Command stdout matches a pattern |
| `PROSE` | text | Always UNTESTABLE. An unsupported statement stays unsupported |

Commands use argv lists. proveit never passes a string to a shell, and it refuses executables that
are off the allowlist in `proveit.json`.

## Verdicts

`VERIFIED` means a check ran and agreed. `CONTRADICTED` means a check ran and disagreed.
`UNTESTABLE` means the checker could not decide, or the claim has no executable form. `SKIPPED`
means policy refused to run it. An error inside a checker produces `UNTESTABLE`. Nothing becomes
`VERIFIED` by accident.

## Commands

| Command | Effect |
|---|---|
| `scan` | Extract, falsify, print the truth table, write `proveit.lock.json` |
| `gate` | Same as `scan`, exit 1 when high-confidence claims are contradicted |
| `drift --base OLD.json` | Show verdict flips, regressions and repairs |
| `verify REPORT.md` | Falsify an AI agent's final report |
| `explain CLAIM_ID` | Print the evidence behind one claim |
| `selftest` | Run nine internal security and consistency checks |
| `demo` | Build a tiny repo that contains one false claim |
| `version` | Print the version |

`--json` emits canonical JSON with sorted keys. `--no-ledger` skips the write. `--strict` includes
heuristic claims in the gate. `--require-verifiable` also fails on `UNTESTABLE` and `SKIPPED`.

## Falsify an agent report

```sh
python3 -m proveit verify handoff.md --root . --gate
```

proveit checks files the agent says it created, re-runs commands the agent says it ran, and records
unfalsifiable completion statements as `UNTESTABLE`. A line such as "all tests pass" with no command
next to it never earns a green verdict. The boss in `agents/00-boss.md` uses the same rule.

## Drift

```sh
python3 -m proveit scan --root .          # writes proveit.lock.json
cp proveit.lock.json /tmp/base.json
# change the version in pyproject.toml from 1.0.0 to 9.9.9
python3 -m proveit scan --root .          # rewrites the ledger
python3 -m proveit drift --base /tmp/base.json --head proveit.lock.json
```

The second scan turns `VERSION_EQ 1.0.0` into CONTRADICTED. `drift` reports that flip as a
regression and exits 1. A claim that degrades from VERIFIED to UNTESTABLE or SKIPPED also exits 1,
since a statement you could once check has become unverifiable.

Claim IDs come from the kind, the normalised arguments and the source document. Line numbers never
enter the ID, so moving a paragraph keeps its history.

## CI

```yaml
- name: proveit
  run: python3 -m proveit gate --root .
```

A GitHub Action lives in `action.yml` and a workflow in `.github/workflows/ci.yml`. The gate fails
on high-confidence contradictions and writes the ledger as an artifact.

## Boundaries

Read `docs/SECURITY.md` before you trust this with anything sensitive.

- proveit needs no LLM and no network. It does not understand prose. Free prose stays `UNTESTABLE`.
- The sandbox runs allowlisted processes in a copied temp workspace with a scrubbed environment, a
  timeout, output caps, process-group kill and POSIX rlimits. It is a stdlib sandbox. Python cannot
  kernel-enforce "network off", so proveit never generates network-dependent checks.
- The ledger is hashed, written atomically under an exclusive lock, and verified on read. A tampered
  ledger raises `LedgerError`. It is not signed and it is not a blockchain.
- `docs/NOVELTY.md` lists prior art. The pieces exist elsewhere; the ledger, the drift and the agent
  report falsification are the parts we could not find in one tool. Novelty verdict: MODERATE.
- `docs/STAR_PLAN.md` explains why 105k stars is an ambition, not a promise. Public repositories
  above 100k stars number around twenty out of millions. The evidence-based base rate for a new
  single-maintainer project sits below 1%.

## Layout

```
proveit/          the CLI and its modules
tests/            unit, adversarial and golden transcript tests
docs/             plan, novelty, security, review log, refactor report
agents/           specialist agent cards and the workflow contract
.skills/          vendored upstream SKILL.md files with a provenance manifest
research/         the four prior-art, demand and security reports with their figures
examples/         a sample repository with one true and one false claim
```

## Contributing

Read `CONTRIBUTING.md`. Before any completion claim, run `python3 -m unittest discover -s tests -v`
and `python3 tools/audit.py`. The boss rejects handoffs without command output.

## License

MIT. See `LICENSE`.

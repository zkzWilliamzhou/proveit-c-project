# Architecture

Vocabulary follows `GLOSSARY.md` and `codebase-design`: module, interface, depth, seam, adapter,
leverage, locality.

## Modules and their interfaces

| Module | Interface | Depth |
|---|---|---|
| `model.py` | `Claim`, `Finding`, `canonical_json`, `sha256_text` | Small immutable domain objects. Every other module depends on them. |
| `config.py` | `Config`, `load_config` | Validates a JSON file into one typed object. |
| `policy.py` | `resolve_executable`, `scrub_env`, `redact`, `resolve_safe`, `safe_*`, `tree_hash` | One place for all security decisions. |
| `sandbox.py` | `Workspace`, `run_bounded` | The IsolationProvider adapter. Hides process creation, limits and copying. |
| `extract.py` | `extract_claims` | ClaimSource adapter for Markdown and config. |
| `agent_report.py` | `extract_report_claims` | ClaimSource adapter for an agent handback. |
| `checks.py` | `run(claim, ctx)`, `CheckContext`, `REGISTRY` | The deep CheckRunner module. All check kinds, path safety, bounded execution and evidence shaping live behind one interface. See ADR-0003. |
| `evaluate.py` | `evaluate_all` | A 28-line adapter that builds the CheckContext and owns the workspace lifetime. |
| `ledger.py` | `build_ledger`, `read_ledger`, `write_ledger`, `verify_ledger` | LedgerStore. |
| `drift.py` | `compare` | Pure function over two Ledgers. |
| `render.py` | `truth_table`, `findings_json`, `drift_table`, `explain` | Renderer. |
| `cli.py` | `main` | Wires the seams and decides exit codes. |

## Data flow

```
ClaimSource (Markdown / config / agent report)
        -> [Claim]
        -> evaluate.py adapter -> checks.run(Claim + CheckContext) -> [Finding]
        -> LedgerStore  -> proveit.lock.json
        -> Renderer     -> truth table / JSON
        -> Gate         -> exit code
LedgerStore (base) + LedgerStore (head) -> compare -> Drift -> Renderer
```

## Seams

The `IsolationProvider` seam is the important one. `sandbox.run_bounded` is the only function that
creates a process. A stronger adapter (bubblewrap, Landlock, a container) can replace it without
touching `evaluate.py`. `ClaimSource` is a second real seam: two adapters already exist
(`extract.py`, `agent_report.py`). A third, such as a commit-message adapter, needs no change to
the CheckRunner.

One adapter is a hypothetical seam. Two adapters make it real.

## Decisions

The deletion test: removing `render.py` would scatter formatting into `cli.py` and `ledger.py` and
would concentrate no complexity, so it stays a shallow but useful module. Removing `policy.py`
would spread symlink, allowlist and redaction logic across four modules, so it is a deep module and
must stay.

`Claim.id` excludes line numbers. That single decision gives `drift` its meaning. Changing it would
break every ledger ever written. See `docs/adr/0001-stable-claim-identity.md`.

`UNTESTABLE` is a verdict, not an exception. A checker that crashes returns `UNTESTABLE` with a
`checker error` detail. See `docs/adr/0002-fail-closed-verdicts.md`.

The CheckRunner was deepened from a shallow nine-branch dispatcher into `checks.py` behind a
registry seam. The golden transcript stayed byte-identical. See `docs/adr/0003-checkrunner-registry.md`,
`docs/REFACTOR_REPORT.md` and `docs/architecture-review.html`.

## Determinism contract

No wall-clock time, no locale-dependent ordering, no colour, no random identifiers in any output.
`canonical_json` sorts keys. Findings sort by claim ID in JSON and by source, line and ID in the
table. The golden transcript in `tests/golden/transcript_v1.json` freezes the whole CLI surface.

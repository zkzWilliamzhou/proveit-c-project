# ADR-0003: One deep CheckRunner module behind a registry seam

Status: accepted. Date: 2026-11-12.

## Context

`evaluate.py` had grown into a 205-line function with nine branches plus a growing set of private
helpers. Adding a check kind meant editing the CLI's import surface, the dispatcher, and the
evidence helpers in the same file. The interface (`evaluate`) was almost as complex as the
implementation, which is the definition of a shallow module. Pure helpers had been pulled out for
testability while the real bugs lived in how they were called.

The `improve-codebase-architecture` skill calls for deepening opportunities found by the deletion
test. Deleting `evaluate.py`'s path-safety logic would scatter symlink and traversal decisions into
four other modules, so that logic needed to concentrate somewhere. `docs/REVIEW_LOG.md` showed the
hot spots: rounds 2, 3, 4 and 5 all touched code that decides how a Claim becomes a Finding.

## Decision

Introduce `proveit/checks.py` as the deep module. Its public interface is one function:

```
run(claim: Claim, ctx: CheckContext) -> Finding
```

`CheckContext` carries root, workspace and config. `REGISTRY` maps each check kind to a private
handler. `evaluate.py` shrinks to a 28-line adapter that builds the context and keeps the workspace
alive. It re-exports `_command_evidence` so the security tests keep their import path.

No public behaviour changed. The golden transcript was frozen before the refactor at sha256
`c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470` (21313 bytes) and is
byte-identical afterwards. See `docs/REFACTOR_REPORT.md`. Review round 11 later re-froze the
transcript to make its recorded argument paths portable; that changed the test artifact's hash,
not any CLI behaviour.

## Consequences

- A new check kind is one function plus one `REGISTRY` entry. `cli.py`, `render.py` and
  `ledger.py` stay untouched.
- All path safety, redaction and process-bounding decisions have locality in one module.
- `evaluate()` remains as the seam for anything that needs a different workspace lifetime.
- `evaluate.py` is now shallow by design. Deleting it would only move wiring into `cli.py`, so the
  deletion test says keep it thin rather than grow it.

## Alternatives rejected

A plugin system with entry points: two adapters do not justify a plugin interface yet. One adapter
is a hypothetical seam. Keeping the big dispatcher: it had no leverage and every review round had to
reason about the whole file. Splitting one file per check kind: that scatters the shared
safe-path logic, which is where the bugs were.

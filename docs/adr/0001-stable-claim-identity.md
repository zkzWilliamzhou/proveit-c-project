# ADR-0001: Stable claim identity

Status: accepted. Date: 2026-11-11.

## Context

`drift` needs to recognise the same claim in two ledgers produced from different tree states. Line
numbers move when anyone edits a paragraph. Source documents get renamed less often. Arguments can
be reformatted with different whitespace.

## Decision

`Claim.id` is the first 20 hex characters of SHA-256 over kind, normalised arguments and source
document, joined by `\x1f`. Line number, origin, confidence and note are excluded. Arguments are
whitespace-normalised but otherwise preserved, including case, because paths are case-sensitive on
Linux.

## Consequences

- Moving a claim inside a document keeps its history.
- Editing the arguments creates a new claim. `drift` reports the old one as removed and the new one
  as added. This is honest: the statement changed.
- Renaming a source document creates new IDs. A future migration could add a rename map. We do not
  add it speculatively.
- IDs are not cryptographic commitments to file content. They identify statements, not bytes.

## Rejected alternatives

Hashing the whole document plus line number: breaks on every insertion. Hashing raw prose: no
executable check exists for raw prose. Using UUIDs regenerated per run: drift becomes impossible.

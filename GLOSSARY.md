# Glossary

The domain language for `proveit`. Architecture discussions use these names exactly.

| Term | Meaning |
|---|---|
| Claim | A falsifiable statement extracted from a document or an agent report. Has a kind, arguments, a source and a stable ID. |
| Finding | A Claim plus a verdict, a detail line and evidence. |
| Verdict | One of VERIFIED, CONTRADICTED, UNTESTABLE, SKIPPED. |
| Evidence | The deterministic record behind a verdict: path state, command output hashes, exit code, error. |
| Truth table | The ordered set of Findings shown to a human or emitted as JSON. |
| Ledger | The persisted, hashed record of every Finding for one tree fingerprint. |
| Tree fingerprint | A SHA-256 over the sorted paths and contents of scanned documents. Stands in for a commit without requiring git. |
| Claim identity | A hash of kind, normalised arguments and source document. Independent of line numbers. |
| Drift | A verdict change for the same claim identity between two Ledgers. |
| Regression | A drift from VERIFIED to CONTRADICTED. |
| Repair | A drift from CONTRADICTED to VERIFIED. |
| ClaimSource | The seam that turns Markdown, config or an agent report into Claims. |
| CheckRunner | The seam that turns a Claim into a Finding using a sandbox adapter. |
| LedgerStore | The seam that persists and verifies a Ledger atomically. |
| Renderer | The seam that turns Findings or Drift into text or canonical JSON. |
| IsolationProvider | The adapter seam behind bounded execution. The shipped adapter is the stdlib workspace. |
| Gate | The CI decision derived from Findings and policy. |

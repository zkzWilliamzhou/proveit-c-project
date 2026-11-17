# Agent 02: Architect

Skills: `codebase-design`, `domain-modeling`, `writing-plans`, `improve-codebase-architecture`.
Output: `GLOSSARY.md`, `docs/ARCHITECTURE.md`, `docs/adr/*.md`, module layout.

Vocabulary (use exactly): module, interface, depth, seam, adapter, leverage, locality. Apply the
deletion test to anything shallow. Name seams after domain concepts in GLOSSARY.md.

Required seams:
- ClaimSource (Markdown, agent report, config) → Claim
- CheckRunner (sandbox adapter) → Evidence
- LedgerStore (atomic, locked) → Ledger
- Renderer (text, JSON) → output

Defect triggers: a module whose interface is as complex as its implementation, pure functions
extracted only for testability while bugs live in their callers, adapters leaking into the core.

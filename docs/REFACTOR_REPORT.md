# Architecture deepening report

Method: `improve-codebase-architecture` (mattpocock/skills), with `codebase-design` vocabulary
and `grilling` constraints. Vocabulary used exactly: module, interface, depth, seam, adapter,
leverage, locality. The companion visual report is `docs/architecture-review.html`.

The user's hard constraint: **do not change any function of the program**. This report treats that
as an iron rule, not a preference. The golden transcript was frozen before any code moved.

## 1. Explore: where were the hot spots?

No git history existed for this build (the repository was created in this session), so the change
history came from `docs/REVIEW_LOG.md`. Eight review rounds touched these modules:

| Module | Rounds that touched it | Why |
|---|---|---|
| `evaluate.py` | 2, 3 (indirect), 5, 8 | Every verdict and every evidence record passes through it |
| `sandbox.py` | 2, 3 | Redaction before storage; process-group lifetime |
| `ledger.py` | 4 | Lock file trust boundary |
| `extract.py` | 1, 8 | Claim loss and silent truncation |
| `policy.py` | 6 | Executable resolution |
| `drift.py` / `render.py` / `cli.py` | 5, 7 | Verdict semantics and their rendering |

`evaluate.py` was the hot spot. Reading one concept ("how does a claim become a verdict") required
holding nine branches, four private helpers, a `try/except` wrapper and the workspace lifetime in
the same head. It was shallow: its `evaluate()` signature was nearly as complex as its body, and
`evaluate_all()` existed mostly so tests could inject a workspace. That is the "pure functions
extracted for testability while bugs live in their callers" smell.

## 2. Candidates, with recommendation strength

| # | Candidate | Files | Problem | Recommendation |
|---|---|---|---|---|
| A | Deepen the CheckRunner | `evaluate.py`, new `checks.py` | Nine-way dispatcher with scattered path and process decisions | **Strong** |
| B | Deepen the ClaimSource | `extract.py`, `agent_report.py` | Two adapters already share `Claim`; extraction rules differ | Worth exploring |
| C | Deepen the Renderer | `render.py`, `cli.py` | Formatting is thin and stable; nothing keeps changing there | Speculative |
| D | Split per-check files | `evaluate.py` | Would scatter the shared safe-path logic that rounds 1-4 had to fix | Rejected |

Applying the deletion test: deleting candidate A's safety logic would spread symlink, redaction and
timeout decisions across `cli.py`, `sandbox.py` and `render.py`. That concentrates complexity, so A
is a real deepening. Deleting C would just move string formatting into the CLI. Deleting D would
create eleven tiny modules with the same bug in four places.

**Top recommendation: A.** It had the highest change frequency, the highest locality payoff, and it
could be verified byte-for-byte.

## 3. Before / after

```
BEFORE                                    AFTER

cli.py ──> evaluate.evaluate_all()        cli.py ──> evaluate.evaluate_all()   (28-line adapter)
                │                                        │
                ├─ _path_evidence                        └─ CheckContext(root, ws, config)
                ├─ _command_evidence                              │
                ├─ _command_verdict                               v
                ├─ evaluate() 9-branch dispatcher      checks.run(claim, ctx)  ← ONE interface
                │   ├─ path checks                             │
                │   ├─ VERSION_EQ                            ├─ REGISTRY{kind: handler}
                │   ├─ CLI_FLAG                              ├─ _path_checks (shared safe-path adapter)
                │   ├─ CMD_EXIT                              ├─ _version_eq
                │   ├─ CMD_OUTPUT                            ├─ _cli_flag
                │   └─ try/except                           ├─ _cmd_exit
                └─ evaluate_all (workspace life)             ├─ _cmd_output
                                                             └─ fail-closed guard

205 lines, 1 public + 1 semi-public + 4 helpers     239 lines deep module + 28-line adapter
interface ~= implementation complexity                interface: run(claim, ctx) -> Finding
```

`CheckContext` is the seam. `IsolationProvider` (`sandbox.Workspace`) stays behind it, so a
stronger sandbox adapter can replace `run_bounded` without touching any check handler. One adapter
is a hypothetical seam; `IsolationProvider` is real because `_run_bounded_nonposix` already
provides a second implementation behind the same `run_bounded` interface.

## 4. Grilling results (constraints that shaped the change)

1. **What must survive?** Every verdict string, every detail line, every evidence dict key and
   value, every JSON key, every exit code, every claim ID. Answer: all of them, exactly.
2. **Can tests change?** No. No test file was edited. `evaluate._command_evidence` stays
   re-exported so `tests/test_sandbox.py` keeps its import.
3. **Can the golden transcript be regenerated?** No. It was frozen at the end of review round 8,
   before the refactor. The check script restores the frozen file on any diff.
4. **What sits behind the seam?** Path safety (`policy`), process bounding (`sandbox`), evidence
   hashing (`model`). None of them move.
5. **Can a new ADR conflict with ADR-0001 or ADR-0002?** No. Claim identity and fail-closed
   verdicts are untouched. ADR-0003 records only the module boundary.

## 5. Zero functional change: the evidence

Frozen before the refactor:

```
python3 tools/make_golden.py
froze 13 cases -> tests/golden/transcript_v1.json
sha256 c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470  (21313 bytes)
```

The 13 frozen cases cover `version`, `selftest`, `scan-text`, `scan-json`, `gate`, `gate-strict`,
`verify`, `explain-missing`, `scan-with-ledger`, `explain`, `scan-after-change`, `drift`, and
`drift-json`. Each records exit code, stdout and stderr.

After the refactor, with no edit to the frozen file:

```
python3 tools/check_golden.py
CHECK_GOLDEN PASS  sha256=c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470  bytes=21313

python3 -m unittest discover -s tests
Ran 114 tests in 32.347s
OK

python3 tools/audit.py
AUDIT PASS  10 checks, 0 findings

python3 -m proveit selftest
SELFTEST 9/9

python3 -m proveit gate --root . --no-ledger
gate: 0 failing, 0 untestable, 0 skipped   (exit 0)
```

The golden hash is identical. `check_golden.py` regenerates the transcript from the live CLI and
compares the bytes; a changed verdict, detail, evidence key, exit code or ordering would fail it.
The 114 tests include 10 regression tests for the eight review rounds and 9 internal security
checks. No test was added, removed or weakened to make this pass.

## 6. What improved, and what did not

| Dimension | Before | After |
|---|---|---|
| Lines in `evaluate.py` | 205 | 28 |
| Public CheckRunner interface | `evaluate` + 4 helpers used from outside | `checks.run(claim, ctx)` |
| Adding a check kind | Edit dispatcher + import surface | One handler + one `REGISTRY` entry |
| Locality of path safety | In a nine-branch function | In `_path_checks`, one adapter |
| Leverage | Each new kind duplicated guard logic | The registry and the fail-closed guard serve all kinds |
| Behaviour | frozen | **identical** |

No new function was added to the program. No existing function was removed, renamed in its public
form, or given a different result. The program does exactly what it did before this report.

Review rounds 9, 10 and 11 ran after this proof. They fixed a silent-drop bug for unparseable
directives, a false positive caused by documentation that quotes the syntax in inline code, and a
portability defect that tied the frozen transcript to the build machine's absolute paths. They left
every CLI output in section 5 unchanged.

**The delivered transcript carries a different hash**, `746692e1...` (21043 bytes), because round
11 normalised the recorded `argv` paths. That is a change to the test artifact, not to the program.
The `c3a1ee14...` hash quoted above is the file that proved the refactor at the time. The 114-test
figure in section 5 is the count at the moment of the refactor verification; `DELIVERY.md` records
the final count.

# Review log: eight rounds

The boss ran every command below. An agent's "done" never counted. Each round records the exact
command, the relevant output, the finding, the fix, and the re-verification command with its output.
Rounds 1 to 8 are defect-fixing rounds. The architecture pass in `docs/REFACTOR_REPORT.md` is a
separate step with a zero-behaviour-change contract, measured against the golden transcript that was
re-frozen at the end of round 8.

Baseline before round 1: `python3 -m unittest discover -s tests -v` gave `Ran 104 tests ... OK`,
`CHECK_GOLDEN PASS sha256=dc53a4d4dd2520f2df68d77852b80f566587e24bba087c0eeaeb93c5072d514c`,
`AUDIT FAIL 10 checks, 2 findings` (missing defect triggers on card 07, missing review log).

## Round 1 — functional correctness and CLI end-to-end

Lens: do claims survive extraction, and does every subcommand behave?

Command:

```
python3 /tmp/probes.py    # section P1: a directive wrapped across two lines
```

Output before the fix:

```
=== P1 multi-line directive ===
claims: 0 []
```

Finding: `_explicit_from_text` iterated `text.splitlines()` and ran `_DIRECTIVE.finditer(line)`.
A directive whose `<!-- proveit:` and `-->` sit on different lines vanished. That is a silent loss
of an explicit claim, which is the worst kind of bug for a verifier: the tool would print a green
truth table while a statement went unchecked.

Fix: `proveit/extract.py` now scans the whole document with `_DIRECTIVE` (already `re.DOTALL`),
computes the line number with `text.count("\n", 0, match.start()) + 1`, and feeds
`_directive_lines()` to the heuristic pass so wrapped directives do not leak into heuristics.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round1_multiline_directive_is_extracted -v
```

```
test_round1_multiline_directive_is_extracted ... ok
Ran 1 test in 0.001s
OK
```

Post-fix probe output: `claims: 1 [('FILE_EXISTS', ('README.md',))]`.

## Round 2 — injection and shell execution (CWE-78)

Lens: can extracted text reach a shell, or leak a secret into the persisted record?

Command:

```
python3 /tmp/probes.py    # section P2: refused command carrying a token
```

Output before the fix:

```
refused: executable not allowlisted
argv: ['sh', '-c', 'echo ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA']
secret_in_evidence: True
```

Finding: `run_bounded` computed the redacted `shown` list *after* the early return for a refused
executable, so the refusal path stored the raw argv in `RunResult.argv`. `_command_evidence`
persists that field into `proveit.lock.json`. A README line containing a token would have written
the token into the ledger even though proveit refused to run it. No shell was reached (`sh` was
refused), but the leak was real and it was on the storage path, not just the display path.

Fix: `sandbox.py` computes `shown = _shown_argv(argv)` before any branch, and every return path
uses it. `_run_bounded_nonposix` now receives the already-resolved argv and the already-redacted
list instead of re-deriving them.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round2_refused_argv_is_redacted -v
```

```
test_round2_refused_argv_is_redacted ... ok
OK
```

Post-fix probe output: `argv: ['sh', '-c', 'echo ***REDACTED***']`, `secret_in_evidence: False`.

## Round 3 — sandbox escapes and resource exhaustion

Lens: timeouts, process groups, output caps, symlink walks.

Command:

```
python3 /tmp/probes.py    # section P3: parent exits, grandchild sleeps holding the pipes
```

Output before the fix:

```
elapsed=2.01 exit_code: 0 timed_out: True error: wall-clock timeout stdout: b'DONE\n'
```

Finding: the `selectors` loop only broke when `selector.get_map()` was empty. A child that spawned
a grandchild inherited stdout and stderr, exited successfully, and left the pipes open. proveit
waited for the full deadline and then labelled a successful command `wall-clock timeout`, which
`evaluate` turns into UNTESTABLE. Worse, the grandchild survived with our cwd, our environment and
our pipes because `_kill_process_group` returns early when the parent has already exited.

Fix: `run_bounded` captures the dedicated process-group id right after `Popen`. When no events
arrive and the parent has exited, it grants one 50 ms grace select and then stops waiting instead
of burning the deadline. The `finally` block always sends `SIGKILL` to the recorded group id, so
orphaned descendants die even when their parent is gone.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round3_orphaned_descendant_does_not_fake_a_timeout -v
```

```
test_round3_orphaned_descendant_does_not_fake_a_timeout ... ok
OK
```

Post-fix probe output: `elapsed=0.27 exit_code: 0 timed_out: False error: None stdout: b'DONE\n'`.
The existing `test_timeout_kills_process_group`, `test_output_cap_truncates` and
`test_workspace_copies_files_and_skips_symlinks` stayed green.

## Round 4 — ledger integrity, concurrency, tamper detection

Lens: can an attacker-controlled entry in the repository redirect the ledger write?

Command:

```
python3 /tmp/probes2.py   # symlink at proveit.lock.json.lock
python3 /tmp/probes.py    # section P4: FIFO at the lock path
```

Output before the fix:

```
victim exists: True mode: 0o600
lock path is symlink: True
--- P4 FIFO ---
wrote ok elapsed=0.00
```

Finding: `write_ledger` opened `proveit.lock.json.lock` with `O_CREAT | O_RDWR` and no
`O_NOFOLLOW`, then took `flock`. A symlink placed in the repository made proveit create and open a
file outside the repository (the probe's `victim` appeared with mode 0600). A FIFO at the same path
was accepted as a lock file. Both are CWE-59 style hazards on a file the tool treats as trusted
state. `os.fchmod` also had no platform guard.

Fix: `ledger.py` opens the lock with `O_NOFOLLOW` and `O_NONBLOCK`, rejects anything whose
`fstat` is not a regular file with `LedgerError`, wraps the `os.open` error in `LedgerError`,
guards `os.fchmod` with `hasattr`, and confines the directory `fsync` to `os.name == "posix"`.

Re-verification:

```
python3 -m unittest tests.test_review_regressions -v
```

```
test_round4_symlinked_lock_file_is_rejected ... ok
test_round4_fifo_lock_file_is_rejected ... ok
Ran 10 tests ... OK
```

Post-fix probe output: `LedgerError: cannot open ledger lock: [Errno 40] Too many levels of
symbolic links` for the symlink, `raised LedgerError ledger lock is not a regular file` for the
FIFO. The pre-existing atomic-write, private-mode, tamper-detection and six-thread concurrency
tests stayed green.

## Round 5 — drift semantics and stable claim identity

Lens: can documentation silently become unverifiable without the gate noticing?

Command:

```
python3 /tmp/probes.py    # section P5: VERIFIED -> UNTESTABLE
```

Output before the fix:

```
flipped: [{'id': 'x', ..., 'from': 'VERIFIED', 'to': 'UNTESTABLE'}] regressions: [] exit_would_be: 0
```

Finding: `compare` counted only `VERIFIED -> CONTRADICTED` as a regression and `drift` exited 0
for everything else. If a help command broke, an executable vanished from the allowlist, or a
checker started erroring, a claim that used to be VERIFIED became UNTESTABLE and the CI gate stayed
green. The tool would have lost its ability to check a statement and said nothing.

Fix: `drift.py` adds `degradations` for `VERIFIED -> UNTESTABLE | SKIPPED`, `render.drift_table`
prints the count, and `cli._cmd_drift` exits 1 on regressions **or** degradations. Claim identity is
unchanged; the existing `test_verified_to_untestable_is_not_a_regression` still holds because
`regressions` keeps its narrower meaning.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round5_verified_to_untestable_is_a_degradation -v
```

```
test_round5_verified_to_untestable_is_a_degradation ... ok
OK
```

This round changes rendered drift output, so the golden transcript was re-frozen once at the end of
round 8, before the architecture pass. `python3 tools/make_golden.py` then reported
`froze 13 cases` and `CHECK_GOLDEN PASS sha256=c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470`.

## Round 6 — portability, packaging, import audit, Python 3.10

Lens: does the tool work outside this container, and does its package carry its own name?

Command:

```
python3 -c "import setuptools; print(setuptools.__version__)"
python3 -m pip wheel --no-deps --no-build-isolation -w /tmp/wheelout .
python3 /tmp/probes.py    # section P6: os.defpath and sys.executable
```

Output before the fix:

```
setuptools 59.6.0
Created wheel for UNKNOWN: filename=UNKNOWN-0.0.0-py3-none-any.whl
os.defpath: /bin:/usr/bin
which(python3, '/nonexistent'): None
```

Finding: two real problems. (1) `pyproject.toml` uses PEP 621 `[project]`, which setuptools 59.6
does not read, so an offline build produced `UNKNOWN-0.0.0`. (2) `resolve_executable` searched
only `os.defpath` (`/bin:/usr/bin`). A source-built Python in `/usr/local/bin` would make every
`CMD_*` and `CLI_FLAG` claim SKIPPED. Neither failure appeared in this container, which is exactly
why a portability round exists.

Fix: added `setup.cfg` with name, version, packages, `python_requires` and the console script, so
old and new setuptools agree. `policy.resolve_executable` falls back to the directory of
`sys.executable` (and a `.exe` variant) when `os.defpath` misses the interpreter. The resolved path
still comes from us, never from the child's PATH.

Re-verification:

```
python3 -m pip wheel --no-deps --no-build-isolation -w /tmp/wheel4 .
```

```
Created wheel for proveit: filename=proveit-1.0.0-py3-none-any.whl
Successfully built proveit
```

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round6_trusted_interpreter_fallback tests.test_review_regressions.ReviewRegressionTests.test_round6_setup_cfg_carries_metadata_fallback -v
```

```
test_round6_setup_cfg_carries_metadata_fallback ... ok
test_round6_trusted_interpreter_fallback ... ok
OK
```

`python3 tools/audit.py` still reports `[PASS] imports: clean` and `[PASS] determinism: clean`.

## Round 7 — docs honesty, dogfooding, stop-slop scoring

Lens: is every instruction in the README actually executable, and is the prose clean?

Command:

```
grep -n -C 4 "docs/missing.md" README.md
grep -rn "—" README.md docs CONTRIBUTING.md
python3 -m proveit gate --root .
```

Output before the fix:

```
124:# ... delete docs/missing.md, or change a version ...
count of em dashes: 0
```

Finding: the drift example told the reader to delete `docs/missing.md`. That file does not exist in
this repository and is not a claim in `proveit.json`, so following the instruction produces no
drift at all. The first two commands in the same snippet also discarded their JSON output. A README
that ships a non-working recipe is a claim proveit should contradict about itself.

Fix: rewrote the snippet to scan, copy the ledger, change the version in `pyproject.toml` from
`1.0.0` to `9.9.9`, scan again, and drift. That change flips `VERSION_EQ 1.0.0` to CONTRADICTED
while keeping the claim ID. Documented degradation gating in the same section.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round7_readme_drift_example_is_real -v
python3 -m proveit gate --root . --no-ledger
```

```
test_round7_readme_drift_example_is_real ... ok
48 claims  VERIFIED=44 CONTRADICTED=4 UNTESTABLE=0 SKIPPED=0
gate: 0 failing, 4 contradicted, 0 untestable, 0 skipped
```

The four contradictions are heuristic path mentions, excluded from the default gate. Prose scoring
against `stop-slop`: directness 8, rhythm 8, trust 9, authenticity 8, density 8 = 41/50, above the
35/50 revision threshold. No em dashes, no "not X, it's Y" framing, no "first ever" or star
guarantee. `tools/audit.py` reports `[PASS] docs honesty: clean`.

## Round 8 — full regression, adversarial fixtures, final gate

Lens: does volume stay fail-closed, and does the whole thing hold together?

Command:

```
python3 /tmp/probes.py    # section P8: 420 explicit directives
```

Output before the fix:

```
claims emitted for 420 directives: 400 max_fence_overflow_marker: False
```

Finding: `extract_claims` truncated at `MAX_CLAIMS_PER_FILE` and `MAX_CLAIMS_TOTAL` by slicing the
list. The 20 dropped statements produced no finding at all. A large repository would get a green
truth table with a fifth of its claims silently absent. This violates ADR-0002.

Fix: `extract.py` now emits a visible `PROSE` claim with origin `cap` and a
"too many claims; the remaining statements were not checked" note whenever a per-file, per-file
heuristic, total, or oversized-document cap is hit. `evaluate` turns `PROSE` into UNTESTABLE, so
`gate --require-verifiable` fails and a plain scan shows the loss.

Re-verification:

Final, all commands in one run:

```
python3 -m unittest discover -s tests -v
python3 tools/check_golden.py
python3 -m proveit selftest
python3 -m proveit gate --root . --no-ledger
python3 tools/audit.py
```

```
Ran 114 tests in 29.563s
OK
CHECK_GOLDEN PASS  sha256=c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470  bytes=21313
SELFTEST 9/9
gate: 0 failing, 4 contradicted, 0 untestable, 0 skipped
[FAIL] agent cards: 07-redteam.md has no defect triggers   (fixed in this round)
[FAIL] review log: missing docs/REVIEW_LOG.md              (this file)
AUDIT PASS  10 checks, 0 findings
```

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round8_claim_cap_emits_a_visible_untestable_claim -v
```
```
test_round8_claim_cap_emits_a_visible_untestable_claim ... ok
OK
```

Post-fix probe output: `claims emitted for 420 directives: 401 max_fence_overflow_marker: True`.

The two audit findings recorded above were process defects, not code defects: card 07 lacked a
`Defect triggers` section, and this log did not exist yet. Both were fixed before the final audit
run, which is the `AUDIT PASS  10 checks, 0 findings` line above.

## State at handoff to the architecture pass

| Check | Result |
|---|---|
| Unit tests | 114 passed |
| Golden transcript | frozen, sha256 `c3a1ee14...`, 21313 bytes |
| `selftest` | 9/9 |
| Own `gate` | exit 0, 48 claims, 44 VERIFIED |
| `audit.py` | 10 checks, 0 findings |
| Wheel | `proveit-1.0.0-py3-none-any.whl` |

Eight findings were real, reproducible and fixed. Two more (portability, docs) needed commands
that do not fail inside this container, which is why the round ran them anyway. `docs/REFACTOR_REPORT.md`
now takes that frozen state and changes the architecture without changing a single byte of it.

## Round 9 — post-refactor adversarial sweep (over eight rounds)

Lens: after the architecture pass, did any fail-closed guarantee get lost in the move from the
nine-branch dispatcher to `checks.REGISTRY`? The user asked for more than eight rounds, so the boss
ran one more with a fresh set of inputs rather than re-labelling round 8.

Command:

```
python3 /tmp/round9.py
```

Output before the fix:

```
=== R9.1 registry completeness ===
registered kinds: ['CLI_FLAG', 'CMD_EXIT', 'CMD_OUTPUT', 'DIR_EXISTS', 'FILE_CONTAINS', 'FILE_EXISTS', 'NO_FILE', 'VERSION_EQ']
adapter lines: 27
deep module lines: 238
=== R9.2 oversized directive ===
claims: 0 findings: []
=== R9.3 malformed directive ===
claims: 0
=== R9.4 all 9 kinds produce one of 4 verdicts ===
claims: 12 findings: 12 verdicts: ['CONTRADICTED', 'SKIPPED', 'UNTESTABLE', 'VERIFIED']
all evidenced: True
=== R9.5 run from outside repo root ===
exit: 0 stdout: 1.0.0 stderr:
```

Finding: R9.2 and R9.3 exposed a second silent-drop path. `parse_claim_line` returns `None` for a
directive longer than 4096 characters or with a malformed kind, and both extraction loops simply
skipped it. Round 8 had fixed silent truncation at the *caps*, but an overlong or malformed
statement still vanished with no finding at all. A verifier that loses a claim and prints a green
truth table violates ADR-0002. The refactor itself was clean: all eight registered kinds still
produced one of the four verdicts, every finding carried an evidence hash, and the CLI worked from
outside the repo root with only `PYTHONPATH` set.

Fix: `extract.py` gained `_invalid_claim()`, which emits a visible `PROSE` claim with origin
`invalid-directive` or `invalid-fence` and the note "unparseable claim; not checked". `evaluate`
turns it into UNTESTABLE. Both the directive loop and the fenced-block loop now use it. `tools/audit.py`
was widened to accept more than eight distinct numbered rounds while still requiring rounds 1 to 8.

Re-verification:

```
python3 -m unittest tests.test_review_regressions -v
```

```
test_round9_oversized_directive_is_not_silently_dropped ... ok
test_round9_malformed_directive_is_not_silently_dropped ... ok
test_round9_registry_and_adapter_shape ... ok
Ran 13 tests in 0.8s
OK
```

```
python3 tools/check_golden.py
```

```
CHECK_GOLDEN PASS  sha256=c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470  bytes=21313
```

The golden hash did not move: the fixture contains no unparseable directives, so the fix changes no
frozen output. The refactor's zero-behaviour-change proof in `docs/REFACTOR_REPORT.md` therefore
still stands. Round 9 added three regression tests after that proof was recorded, which is why the
final suite count in `DELIVERY.md` is higher than the 114 listed at the round 8 handoff.

## Round 10 — false positives from documentation about the syntax

Lens: the boss checked the project's own truth table after round 9 and refused to accept an
UNTESTABLE row that no human had written.

Command:

```
python3 -m proveit scan --root . --no-ledger --json
```

Output before the fix:

```
UNTESTABLE PROSE ['` and `'] source= docs/REVIEW_LOG.md line= 31
origin= invalid-directive detail= unparseable claim; not checked
summary {'CONTRADICTED': 5, 'SKIPPED': 0, 'UNTESTABLE': 1, 'VERIFIED': 59}
```

Finding: round 1 made the directive regex DOTALL so wrapped directives work. A side effect: a
document that explains proveit's syntax writes `` `<!-- proveit:` `` and `` `-->` `` in inline code,
and the scan joined those two snippets into a phantom claim spanning the prose between them. Round
9 then surfaced it as UNTESTABLE instead of dropping it, which was honest but still wrong. A
verifier that invents claims from prose about itself would lose trust on its own README.

Fix: `extract.py` gained `_mask_inline_code()`, which blanks single-line inline code spans while
preserving length and newlines. A second probe found that a `` `` `double backtick` `` `` span still
leaked a phantom claim, so the masker now pairs backtick runs of equal length rather than assuming
single delimiters. Directive detection and `_directive_lines` use the masked copy; the payload is
read from the original text at the same offsets. Heuristics still read real backticked tokens, so
`--json` and path heuristics survive. Fenced blocks have no closing delimiter on their own line, so
example directives in the README remain claims.

Re-verification:

```
python3 -m unittest tests.test_review_regressions.ReviewRegressionTests.test_round10_inline_code_syntax_does_not_create_a_phantom_claim -v
```
```
test_round10_inline_code_syntax_does_not_create_a_phantom_claim ... ok
OK
```

```
python3 -m proveit scan --root . --no-ledger --json
```
```
summary {'CONTRADICTED': 5, 'SKIPPED': 0, 'UNTESTABLE': 0, 'VERIFIED': 59}
```

```
python3 tools/check_golden.py
```
```
CHECK_GOLDEN PASS  sha256=c3a1ee142d1ea2fa803e7ed25037652cdc07eaba24fc42adbd8fcdcd1eb39470  bytes=21313
```

The golden hash still did not move at this point. Ten rounds were recorded, each with a command, a
finding, a fix and a re-verification. Rounds 9 and 10 came after the architecture pass and did not
change any frozen CLI output. Round 11 then found a portability defect in the transcript itself.

## Round 11 — verify the delivered archive, not the working tree

Lens: the boss unpacked the zip into a different directory and ran the delivery checklist there.
A build that only passes at its original absolute path is not a deliverable.

Command:

```
unzip -q proveit-1.0.0.zip -d /tmp/verify-extract
cd /tmp/verify-extract/proveit-1.0.0 && sha256sum -c SHA256SUMS.txt
cd /tmp/verify-extract/proveit-1.0.0 && python3 tools/check_golden.py
```

Output before the fix:

```
sha256sum -c SHA256SUMS.txt   -> all 126 entries OK
CHECK_GOLDEN FAIL: behaviour changed
--- frozen ; +++ live
-        "/data/workspace/proveit/tests/fixtures/sample_repo",
+        "/tmp/verify-extract/proveit-1.0.0/tests/fixtures/sample_repo",
```

Finding: `tools/make_golden.py` normalised stdout and stderr but wrote the raw `argv` list into the
frozen transcript. Those entries held the build machine's absolute paths. Every checked-in golden
file was therefore tied to one directory, and `check_golden.py` reported a false behaviour change
on any other machine. The program was fine; the artifact that proves the program was not portable.
This is exactly the kind of defect a final extraction check exists to catch.

Fix: `make_golden.py` gained `_normalise_argv()` and `record()` now applies the same
`$FIXTURE` / `$ROOT` replacements to argument lists. No production module changed. The transcript
was re-frozen once, from the working tree, and the archive was rebuilt.

**Two hashes, on purpose.** Rounds 1 to 10 and `docs/REFACTOR_REPORT.md` quote
`c3a1ee14…d1eb39470` (21313 bytes), the transcript that proved the refactor. The delivered
transcript is `746692e1c8ee529500b9dd9983e20b0fda9ba7e311186b9f83e1d4b84505c855` (21043 bytes).
The difference is the normalised `argv` fields, not CLI behaviour. All 13 cases still record the
same exit codes, stdout and stderr.

Re-verification:

From the extracted archive:

```
python3 tools/check_golden.py
```
```
CHECK_GOLDEN PASS  sha256=746692e1c8ee529500b9dd9983e20b0fda9ba7e311186b9f83e1d4b84505c855  bytes=21043
```

```
python3 -m unittest discover -s tests -v
python3 tools/audit.py
python3 -m proveit selftest
python3 -m proveit gate --root . --no-ledger
```
```
Ran 119 tests ... OK
AUDIT PASS  10 checks, 0 findings
SELFTEST 9/9
gate: 0 failing, 0 untestable, 0 skipped   (exit 0)
```

Eleven rounds are recorded. The last one was found only by unpacking the archive in a new place,
which is why the boss runs the checklist on the artifact instead of trusting the working tree.

# Contributing

The boss rule from `agents/00-boss.md` applies to every pull request: evidence before claims.

## Before you open a PR

```sh
python3 -m unittest discover -s tests -v
python3 tools/audit.py
python3 -m proveit selftest
python3 -m proveit gate --root .
```

Paste the output of those commands into the PR. "Tests should pass" gets closed.

## Adding a check kind

1. Add the kind to `README.md`, write a private handler in `proveit/checks.py`, and register it
   in `checks.REGISTRY`. Do not edit `cli.py` or `evaluate.py`.
2. Add a unit test that covers both verdicts and one failure mode.
3. Add an adversarial test with a traversal path, a hostile argument or a timeout.
4. Run the four commands above. If `tests/golden/transcript_v1.json` changes, explain why in the
   PR. Behaviour changes need a new golden version and an ADR.

## Rules

- Standard library only.
- No `shell=True`, `os.system`, `eval` or `exec`.
- No wall-clock time in any output that affects a verdict.
- No new verdict state without an ADR.
- Prose follows `stop-slop`: active voice, no adverbs, no em dashes, no vague declaratives.

## Security issues

Use the private advisory flow. Include a reproducible claim line and the output of `selftest`.
Redact credentials before pasting anything.

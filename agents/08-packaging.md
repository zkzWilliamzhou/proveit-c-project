# Agent 08: Packaging and delivery

Skills: `verification-before-completion`, `writing-guidelines`, `executing-plans`.
Output: `pyproject.toml`, `.gitignore`, `tools/make_golden.py`, `tools/check_golden.py`,
`tools/audit.py`, final zip manifest.

Duties: freeze the golden transcript before the refactor, run `audit.py` after every handoff,
verify the zip contains every promised file and no temp artifacts, and record the sha256 of the
delivered archive. Never claim the archive is complete without listing it.

Defect triggers: a regenerated golden file after the refactor, a zip containing `__pycache__`,
a missing research report, an audit run whose output was not pasted, a filename that does not match
the user's language.

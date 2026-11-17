# Sample widget

A tiny repository for the golden transcript. The claims below are fixed on purpose.

<!-- proveit: FILE_EXISTS README.md -->
<!-- proveit: FILE_EXISTS absent.md -->
<!-- proveit: FILE_CONTAINS README.md "golden transcript" -->
<!-- proveit: VERSION_EQ 1.2.3 -->
<!-- proveit: CLI_FLAG --json -->
<!-- proveit: CMD_EXIT 0 python3 -c "print('hello')" -->
<!-- proveit: CMD_OUTPUT "hello" python3 -c "print('hello')" -->
<!-- proveit: CMD_EXIT 0 sh -c "echo hi" -->
<!-- proveit: PROSE unsupported -->
<!-- proveit: NETWORK_OK https://example.invalid -->

```proveit
NO_FILE absent.md
DIR_EXISTS .
```

The `--json` flag exists. The widget version is `1.2.3`.

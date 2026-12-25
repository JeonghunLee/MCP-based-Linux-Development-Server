# Pytest

Tests of the boards, one folder for each board or pipeline, for example `board-a/`. A pipeline runs them in its `test`
step, and the step fails if a test fails:

```toml
[test]
functions = { command = ["{programs}/linux-dev-pytest", "-q", "{mcp}/pytest/board-a"], uses = ["psu-1"] }
```

- Pytest starts in the directory of the project.
- The pipeline has locked the board. List the instruments that a test uses in `uses`, so that they are locked as well.
- Helpers for debug probes and instruments are in `mcp/fixtures/`.
- Do not add an `__init__.py` to this folder: Python would load it instead of the program pytest.

The tests of the MCPs themselves are in `mcp/unittest/`, only in the repository.

# Steps of the pipeline "ct". Its settings are in ct.toml.

# CT
step tests linux-dev-pytest -q "$MCP_DIR/pytest/test_cases" \
    --test-id "${TEST_ID:-CT-*}" --fixture-mode "${FIXTURE_MODE:-mock}"

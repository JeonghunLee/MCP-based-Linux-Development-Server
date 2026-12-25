# Steps of the pipeline "ct". Its settings are in ct.toml.

# CT, first without hardware: a test that is broken itself never reaches the real devices.
if [ "${FIXTURE_MODE:-mock}" = hil ]; then
    step mock env -u RUN_DIR linux-dev-pytest -q "$MCP_DIR/pytest/test_cases" --test-id "$TEST_ID" --fixture-mode mock
fi

# CT
step tests linux-dev-pytest -q "$MCP_DIR/pytest/test_cases" \
    --test-id "${TEST_ID:-CT-*}" --fixture-mode "${FIXTURE_MODE:-mock}"

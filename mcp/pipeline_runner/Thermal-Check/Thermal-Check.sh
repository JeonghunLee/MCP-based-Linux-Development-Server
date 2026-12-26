# Steps of the pipeline "Thermal-Check", from top to bottom. Its settings are in Thermal-Check.toml.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode mock --test-id "$1"; }
export -f tests

step image bash -c 'tests "CT-THERMAL-001"'                      # the camera gives a useful image
step parts bash -c 'tests "CT-THERMAL-002,CT-THERMAL-003"'       # each part, and places that are too warm
step warm-up bash -c 'tests "CT-THERMAL-004,CT-THERMAL-005"'     # what warms up, and how warm it will become

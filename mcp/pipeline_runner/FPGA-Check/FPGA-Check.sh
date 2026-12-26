# Steps of the pipeline "FPGA-Check", from top to bottom. Its settings are in FPGA-Check.toml.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode mock --test-id "$1"; }
export -f tests

step logic bash -c 'tests "CT-FPGA-002"'                             # one part alone: a PWM
step fifo bash -c 'tests "CT-FPGA-003,CT-FPGA-004"'                  # the connection to the server
step calculation bash -c 'tests "CT-FPGA-005"'                       # a multiplier behind it, with all inputs
step signals bash -c 'tests "CT-FPGA-006"'                           # record signals inside the FPGA

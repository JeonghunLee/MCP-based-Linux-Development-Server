# Steps of the pipeline "Board-ESP32-Radio", from top to bottom. Its settings are in Board-ESP32-Radio.toml.
# Two boards: the ESP32 sends, the ESP32-S3 listens. Only frames of the own board are kept.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode hil --test-id "$1"; }
export -f tests

step alive bash -c 'tests "CT-UART-003"'                      # one tick a second, none is missing
step sniffer bash -c 'tests "CT-SNIFFER-001"'                 # the instrument first: complete and in order
step radio --pause 1 bash -c 'tests "CT-ESP32-002"'           # the radio of the board
step signal --pause 1 bash -c 'tests "CT-SNIFFER-002"'        # how strong the board is heard
step repeats --pause 1 bash -c 'tests "CT-SNIFFER-003"'       # it sends again when nobody answers

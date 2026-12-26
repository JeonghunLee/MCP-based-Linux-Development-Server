# Steps of the pipeline "Board-ESP32-Profile", from top to bottom. Its settings are in Board-ESP32-Profile.toml.
# It only measures and does not write the flash.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode hil --test-id "$1"; }
export -f tests

step alive bash -c 'tests "CT-UART-003"'                      # one tick a second, none is missing
step memory --pause 1 bash -c 'tests "CT-ESP32-001"'          # free memory
step tasks --pause 1 bash -c 'tests "CT-ESP32-005"'           # time of each task of FreeRTOS
step functions --pause 1 bash -c 'tests "CT-PROFILE-001"'     # time of each function, through USB-JTAG
step after --pause 2 bash -c 'tests "CT-UART-003"'            # it still works

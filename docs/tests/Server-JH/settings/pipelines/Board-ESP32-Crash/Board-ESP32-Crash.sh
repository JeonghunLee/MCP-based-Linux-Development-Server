# Steps of the pipeline "Board-ESP32-Crash", from top to bottom. Its settings are in Board-ESP32-Crash.toml.
# It crashes and stops the firmware on purpose, and checks that the board helps itself. It does not write the flash.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode hil --test-id "$1"; }
export -f tests

step alive bash -c 'tests "CT-UART-003"'                      # one tick a second, none is missing
step crash --pause 1 bash -c 'tests "CT-ESP32-003"'           # the report names the function, then the board restarts
step watchdog --pause 2 bash -c 'tests "CT-ESP32-004"'        # the watchdog finds the function that hangs
step after --pause 2 bash -c 'tests "CT-UART-003"'            # it works again without help

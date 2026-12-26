# Steps of the pipeline "Board-ESP32-Check", from top to bottom. Its settings are in Board-ESP32-Check.toml.
# It only tests (CT). It writes nothing to the flash, so it is fast and can repeat often.

step alive --expect "tick" --timeout 10                        # the firmware runs
step echo --pause 1 --send "#" --expect "#"                    # USB-UART in both directions
step memory --pause 1 --send $'!test memory\n' --expect "memory free="
step jtag --pause 2 lnxdev-pytest -q "$MCP_DIR/pytest/test_cases" --test-id "CT-JTAG-001,CT-JTAG-002,CT-JTAG-004" --fixture-mode hil
step after-jtag --pause 2 --expect "tick" --timeout 10         # USB-JTAG has let the processor go on

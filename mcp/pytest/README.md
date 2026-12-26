# Pytest

Tests of the boards. A test does not open a port or an instrument itself. It asks for one **fixture**, which connects
the interfaces and instruments, gives them to the test, and disconnects them, also after a failure.

```text
pytest/
├── tests.toml           # settings: instruments for hil, your own groups, time limit
├── conftest.py          # loads the fixtures, selects mock or hil, records the results
├── fixtures/            # combinations: fixture_001_uart_saleae.py; only for a custom test with two or more parts
├── terms.py             # words that the result pages explain
├── single_parts.py      # parts that a test uses alone, without a fixture: digilent, ftdi, saleae, camera, network, iperf
├── test_interfaces/     # communication with the board: uart/, usb/, jtag/, and network/, each with {mock,hil}/
├── test_equipments/     # instruments: ftdi/, digilent/, saleae/, fpga/, thermal_camera/, and wifi_sniffer/, with mock/ and hil/
└── test_cases/          # tests: test_fixture_001_uart_timing.py
```

Run them with `lnxdev-board-test run "CT-FTDI-*" --repeat 10`, and see all of them with `lnxdev-board-test list`.
Instruments for `hil` and your own groups are in `tests.toml`. As one step of a pipeline:

```bash
step uart lnxdev-pytest "$MCP_DIR/pytest" --test-id CT-UART-001 --fixture-mode mock
```

## Rules

1. The number is the same everywhere: `fixture_001_*.py`, `FIXTURE-001`, `fixture_001`, and `test_fixture_001_*.py`.
2. Each test has a `ct` marker with a `test_id` of its own. `--test-id "CT-UART-*"` selects a group.
3. `mock` runs without hardware, `hil` with a real board. Select it with `--fixture-mode`; without it, the marker
   decides. A fixture that has no `hil` mode refuses it and never uses `mock` instead.
4. Ports and serial numbers of real devices are only in `mcp/configs/`, in `devices.toml` and `pytest.test_equipments.<name>.toml`, never here.
5. Hardware that is both an interface and an instrument, such as an FTDI adapter, is described once, in
   `pytest.test_equipments.ftdi.toml`. A fixture opens it once and gives it to both parts.
6. A real board or instrument needs the approval of the user and its lock. The pipeline does both: name it in `device`
   or `uses`.
7. Tests that need no board, such as `test_firmware.py`, need neither a fixture nor a marker.
8. A test that drives pins or a supply has `outputs="..."` in its marker, and one that needs wires has `wiring="..."`.
   In `hil` mode, a group leaves both out, unless the instrument has `allow_outputs = true`. Wires always need a single test.
9. A test of the bench has `needs="D*_hertz"`: the limits of the board in `devices.toml` that it checks.
10. After adding a test, run `python scripts/list_tests.py`. It writes the form for GitHub issues and the pages of the Test Framework.
11. Do not add an `__init__.py` to this folder: Python would load it instead of the program pytest.

A test adds its numbers to `ct_result.metrics` (interface) and `ct_result.statistics` (equipment). They are printed at the
end, so a step can check them, for example with `--max jitter=0.02`. In a pipeline, each result is also saved as
`test/<TEST ID>.json` in the folder of the run.

`ct_result.sub_test("name", svg)` saves a picture with the result. `line_chart` and `logic_chart` of
`sub_mcp.equipment.capture_svg` draw it. With `Waves(svg, vcd(...))` of `sub_mcp.equipment.capture_vcd`, all samples are
also saved for GTKWave.

An OpenOCD configuration belongs to `mcp/configs/`, with the name of the board: `board-a.cfg`.

The structure and the names are the same as in [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/pytest_framework.html).
To move a test here, remove `test_programs.pytest.` from its imports, and read its device from `devices.toml`.

The tests of the MCPs themselves are in `mcp/unittest/`, only in the repository.

# Settings

All settings of the server are in **two places**:

| Place | Settings of |
| :--- | :--- |
| **`mcp/configs/`** | The server, the boards, and the test equipment |
| **`mcp/pipeline_runner/`** | The pipelines: `pipeline_runner.toml` for all of them, and `<name>/<name>.toml` for each one |

## Files in mcp/configs/

| File | Content | Change it when you |
| :--- | :--- | :--- |
| `devices.toml` | Boards: `[devices.board-a]` with UART, GDB, SSH, and power | connect a board |
| `<board>.cfg`, such as `Board-ESP32.cfg` | OpenOCD: the debug probe and the processor of a board, for `openocd = "Board-ESP32.cfg"` in `devices.toml` | connect a board with JTAG or SWD |
| `pytest.test_equipments.saleae.toml` | Saleae logic analyzers: `[equipment.saleae]` | connect one |
| `pytest.test_equipments.wifi_sniffer.toml` | Wi-Fi sniffer, an ESP32-S3: `[equipment.wifi-sniffer]` | connect one |
| `pytest.test_equipments.digilent.toml` | Digilent instruments, such as the Analog Discovery 2: `[equipment.digilent]` | connect one |
| `pytest.test_equipments.ftdi.toml` | FTDI adapters that are used as an instrument: `[equipment.ft2232]` | connect one |
| `pytest.test_equipments.power_supply.toml` | Power supplies: `[equipment.psu-1]` | connect one |
| `supported_list.txt` | Supported boards, chips, and instruments; every update replaces it | never |
| `server.toml` | Folders, the local LLM, GitHub, and repeated tests | change the server |
| `examples/` | Complete settings for typical servers, see its README | never; take one with `lnxdev-config --example` |

The files in the repository work as they are, with the virtual board `sim-1`. The installation copies them to
`~/workspace/mcp/configs/` on the server, only if they do not exist there, so an update never changes your settings.

## Start with an example

```bash
lnxdev-config --example                        # list: Board-ESP32, Board-STM32, Board-Linux, Board-Bench, ...
lnxdev-config --example Board-ESP32 --write    # add its boards, instruments, and pipelines; changes no entry that exists
```

## Let the server write them

`lnxdev-config` finds the connected USB devices and writes their entries. It reads only what Linux knows, opens no
device, and never changes an entry that exists.

```bash
lnxdev-config                                                          # only show
lnxdev-config --write --product ft2232=ESP-Prog                        # write
lnxdev-config --write --board board-a=/dev/ttyUSB1                     # a board and its UART
```

The entry of an FTDI chip fits its type:

| Chip | Channels for UART, SPI, I2C, or JTAG | Channels only for UART |
| :--- | :--- | :--- |
| FT232R, FT-X | - | A; it is not an instrument, only the `serial` of a board |
| FT2232D | A | B |
| FT2232H | A, B | - |
| FT4232H | A, B | C, D |
| FT232H | A | - |

`--product` names what the chip is built into, because USB does not tell it. For the ESP-Prog, channel A is JTAG,
channel B is UART, and `ADBUS2` must not be an output.

## The same hardware as interface and equipment

An adapter such as the ESP-Prog is both: the way to the UART or JTAG of a board, and an instrument. Describe it **once**,
as equipment, and let the board refer to it by name:

| What | Where |
| :--- | :--- |
| USB ID, product, and pins that must not be outputs | `pytest.test_equipments.ftdi.toml`: `[equipment.ft2232]` |
| The board that is connected through it | `devices.toml`: `equipments = ["ft2232"]` |

A plain serial chip that is only the UART of a board needs none of this: `serial` of the board is enough.

Then a lock of the board also covers the adapter, and the other way round, and `get_devices` shows its pins at the board.
The status shows `same hardware as ft2232`. If a board uses the port of an adapter in the equipment settings without this
mark, the status says which line to add.

The Analog Discovery 2 also has an FTDI chip inside, with the USB ID of an ordinary FT232H adapter (`0403:6014`).
It is recognized by its maker, so describe it only in `pytest.test_equipments.digilent.toml`.

## Rules

- The name of a file for equipment is the path of its tests, with dots: `pytest.test_equipments.saleae.toml` belongs to
  `mcp/pytest/test_equipments/saleae/`. For another kind of instrument, add a file with its name; it is found by itself.
  So far only `saleae` has such tests; those of `digilent` and `ftdi` will come from AI-driven-CI-CT.
- A name is used only once, for boards and equipment together. Pipelines, tests, and locks use the same name.
- Changes apply to the next call. Only for `lock_dir`, restart the Main MCP: `systemctl --user restart lnxdev-main_mcp`.
- Describe your boards and equipment only on the server. The files in the repository are public. Never write tokens or
  passwords into any of them. The GitHub token has its own file,
  `~/.config/lnxdev-mcp/github-token`.

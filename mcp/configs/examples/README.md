# Example Settings

Complete settings for typical servers. Each folder is one example.

| Example | Boards | Instruments | Pipelines | Tried with real hardware |
| :--- | :--- | :--- | :--- | :--- |
| `Sim-Boards` | `sim-1`, `Sim-ESP32` | - | `hello`, `Sim-ESP32` | Needs none |
| `Board-ESP32` | ESP32 with USB-UART and USB-JTAG | ESP-Prog (FT2232H) | `Board-ESP32`, and `-Check`, `-Crash`, and `-Profile` of it | Yes |
| `Server-JH` | All of the two above | ESP-Prog, Analog Discovery 2, Wi-Fi sniffer | All of the repository; also `server.toml` | Yes |
| `Board-STM32` | STM32F4 with an ST-Link | - | `Board-STM32`, in the example | No |
| `Board-Linux` | Board with Linux: UART, SSH, power | Power supply | `Board-Linux`, in the example | No |
| `Board-Bench` | Board that is measured | Power supply, multimeter, Digilent, Saleae | `Board-Bench`, in the example | No |

```bash
lnxdev-config --example                        # list
lnxdev-config --example Board-ESP32            # only show
lnxdev-config --example Board-ESP32 --write    # add to the settings
```

It adds only what is missing and never changes an entry that exists. It uses the serial port of a connected adapter, and
names the values that you still have to set. For an example of your own, make a folder here on the server.

The files are public: they have no real address, serial number, or password.

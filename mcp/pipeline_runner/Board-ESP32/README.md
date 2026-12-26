# Board-ESP32

Builds the test firmware with ESP-IDF, writes it to a real ESP32 through JTAG, and tests its UART and a breakpoint.
The firmware is in `firmware/`; the pipeline `Sim-ESP32` runs the same one without hardware.

**It deletes the firmware on the board.** Ask the user before every run.

```bash
lnxdev-pipeline run Board-ESP32 --approved
```

# Board-ESP32-Check

Checks in less than a minute whether the real ESP32 is healthy: its firmware runs, USB-UART and USB-JTAG work, and the
firmware goes on afterwards. A pause before the steps gives the board time.

**It does not write the flash.** The board needs the firmware of the pipeline `Board-ESP32`, so run that one first.

```bash
lnxdev-pipeline run Board-ESP32-Check --approved                             # once
lnxdev-pipeline run Board-ESP32-Check --approved --repeat 20 --interval 5    # 20 times, with 5 seconds between two runs
```

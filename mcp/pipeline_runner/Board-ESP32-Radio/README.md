# Board-ESP32-Radio

Checks the Wi-Fi of the real ESP32 with a second board, an ESP32-S3 with
[wifisniffer](https://github.com/JeonghunLee/wifisniffer) (Copyright (c) JeonghunLee, Apache-2.0).

**It does not write the flash.** The ESP32 needs the firmware of the pipeline `Board-ESP32`.

```bash
lnxdev-pipeline run Board-ESP32-Radio --approved
```

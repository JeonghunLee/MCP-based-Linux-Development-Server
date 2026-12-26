# Crash-Report

Runs a firmware that crashes on purpose on the virtual board, and finds with GDB where it is and which address was wrong.
**An example for finding the cause of a crash.** On the ESP32, `Board-ESP32-Crash` does this.

It needs the tools of the virtual board.

```bash
lnxdev-pipeline run Crash-Report
```

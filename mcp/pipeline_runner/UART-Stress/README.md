# UART-Stress

Sends short and long texts to the virtual board, also after a pause, and waits for the echo. **An example for repeated tests**:
rare errors of a UART only show up in many runs.

```bash
lnxdev-pipeline run UART-Stress --repeat 50
```

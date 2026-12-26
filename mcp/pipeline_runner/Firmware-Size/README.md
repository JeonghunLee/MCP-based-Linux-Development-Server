# Firmware-Size

Builds the example firmware and fails when it needs more memory than allowed. **An example with only CI.**

It needs `binutils-arm-none-eabi`. For your project, change the name of the ELF file and the limits.

```bash
lnxdev-pipeline run Firmware-Size
```

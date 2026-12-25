# Tools

Programs for pipelines and MCPs that are not packages of the system, one folder for each version, for example
`gcc-arm-14.2/`. Write the full path in the pipeline. The programs are installed on the server and not in Git.

These come from Ubuntu with `sudo apt install <package>`:

| Package | Used by |
| :--- | :--- |
| `make`, `binutils-arm-none-eabi` | Example firmware |
| `qemu-system-arm` | Virtual board |
| `gdb-multiarch` | Debug MCP, GDB steps |
| `openocd` | Flash and debug a real board |
| `linux-tools-generic` | Profiling MCP (`perf`) |

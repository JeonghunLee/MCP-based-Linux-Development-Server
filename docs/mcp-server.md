# MCP Server

The server runs on Linux and talks to AI agents over STDIO, either locally or through SSH.

## Install over SSH

Log in to the Linux development server, clone the repository, and run the setup script:

```bash
ssh dev-server
mkdir -p ~/workspace && cd ~/workspace
git clone https://github.com/JeonghunLee/MCP-based-Linux-Development-Server.git project-main
cd project-main
bash scripts/setup.sh
```

The script creates `.venv`, installs the project, runs the tests, and prints the commands that connect an agent. Run it again after pulling changes.

### VS Code

Connect with **Remote-SSH: Connect to Host**, open `~/workspace/project-main`, and choose **Tasks: Run Task**.

| Task | Action |
| :--- | :--- |
| Setup: Install | Run `scripts/setup.sh` |
| Test: Pytest | Run the tests |
| Firmware: Build Example | Build `examples/firmware/hello.elf` |
| Docs: Serve | Serve this site on port 8000 |
| Docs: Build Strict | Build this site and fail on warnings |

## Connect an Agent

Replace `dev-server` with a host from your `~/.ssh/config`. SSH must log in with a key, because STDIO cannot answer a password prompt.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add linux-dev -- ~/workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

## Tools

| Tool | Description | Changes device state |
| :--- | :--- | :--- |
| `get_system_info` | OS, kernel, CPU, memory, root disk, and uptime | No |
| `get_devices` | Shared devices and who has locked them | No |
| `lock_device` | Lock a device for exclusive use, or extend the lock | No |
| `unlock_device` | Release a device locked by this connection | Stops a virtual board |
| `flash_firmware` | Load an ELF file onto a device and start it | Yes |
| `reset_target` | Reset a device and restart its firmware | Yes |
| `read_uart_log` | UART output since the last flash or reset | No |

## Device Locks

List the shared devices in `~/.config/linux-dev-mcp/devices.toml` on the Linux development server:

```bash
mkdir -p ~/.config/linux-dev-mcp
cp configs/devices.example.toml ~/.config/linux-dev-mcp/devices.toml
```

Changes to the file apply to the next tool call. Set `LINUX_DEV_MCP_CONFIG` to use another path.

- Only one connection can hold a device. Other requests fail at once and report the holder.
- Only the connection that locked a device can unlock it.
- A lock ends with `unlock_device`, at its timeout (30 minutes by default, 24 hours at most), or when the connection closes.
- A lock is cooperative. It does not stop programs that access the device without locking it.

The lock is a `flock` on `<lock_dir>/<device>.lock`, so commands in a terminal can share it:

```bash
flock -w 600 /tmp/board-a.lock python -m pytest tests/hil
```

If several Linux accounts share the devices, set `lock_dir` to a directory that all of them can write to, instead of `/tmp`.

## Virtual Board

`flash_firmware`, `reset_target`, and `read_uart_log` work without hardware on a Cortex-M3 board (`mps2-an385`) emulated by QEMU. Real boards are not supported yet.

Install QEMU and the ARM assembler, then build the example firmware:

```bash
sudo apt install qemu-system-arm binutils-arm-none-eabi make
make -C examples/firmware
```

Add a virtual board to `~/.config/linux-dev-mcp/devices.toml`:

```toml
[devices.sim-1]
description = "QEMU Cortex-M3 board"
target = "qemu-mps2-an385"
```

Then ask the agent, for example:

> Lock sim-1, flash /home/me/workspace/project-main/examples/firmware/hello.elf, and show the UART log until "tick" appears.

- All three tools require `lock_device` first.
- The board stops when its lock ends, so its firmware and log are gone after that.
- The log keeps the last 32 KiB and starts again at every flash or reset.
- QEMU does not reproduce exact timing, power behavior, or board-specific peripherals.

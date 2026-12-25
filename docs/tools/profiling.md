# Profiling

<br/>

!!! abstract "Profiling"
    Find out where **firmware** and **Linux processes** spend their time, and which processes use the most memory.

```mermaid
flowchart LR
    FW["Firmware on a <br/> virtual board"] --> PF["profile_firmware"]
    MEM["get_memory_usage"] -->|PID| PERF["get_cpu_profile"]
    PF --> OUT["Percent of time <br/> per function"]
    PERF --> OUT

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class FW,MEM entry
    class PF,PERF result
    class OUT focus
```

## Tools

<br/>

| Tool | Measures | Method |
|---|---|---|
| `profile_firmware` | Functions of the firmware on a virtual board | Samples the program counter |
| `get_cpu_profile` | Functions of one Linux process | `perf record` and `perf report` |
| `get_memory_usage` | Resident memory of the largest Linux processes | `/proc` |

!!! example "Prompt"
    Flash hello.elf on sim-1 and show in which functions it spends its time.

!!! note "Limits of firmware profiling"
    It needs the symbols in the ELF file. QEMU does not model cycle timing, so compare shares, not durations.

## Linux Tools in a Pipeline

<br/>

A [step of a pipeline](pipeline.md#steps) can run a program of the server with a Linux tool. So a run does not only tell that something is slow or wrong, but also where.

```bash
step speed --with perf ./build/host/app          # in which functions it spends its time
step memory --with memcheck ./build/host/app     # memory errors and leaks
step crash --with gdb ./build/host/app           # where it crashed
step network --with tcpdump ./build/host/app     # which packets it sends and receives
```

| Question | Tool | Report shows | The step also fails for |
|---|---|---|---|
| **Slow?** | `perf` | The functions with the most CPU time | - |
| | `strace` | Number of the system calls and the time in them, also while waiting | - |
| | `ltrace` | Calls of library functions | - |
| | `time` | Time, highest memory, and how often it had to wait | - |
| | `vmstat` | Load of the whole computer meanwhile: processors, memory, swap | - |
| **Wrong?** | `memcheck` | Invalid accesses, uninitialized values, and leaks | **Each memory error** |
| | `helgrind` | Data shared by threads without a lock | **Each thread error** |
| | `gdb` | The functions that were running when it crashed | - |
| | `massif` | Highest use of the heap, and who asked for it | - |
| **Communication?** | `tcpdump` | Packets of each network connection | - |
| | `usbmon` | Transfers of each USB device | - |

The most important lines are in the report. The whole output is in `run-001/profiling/`, next to the log of the step: `speed.perf` for `perf report -i`, and `network.pcap` for Wireshark.

!!! note "Programs of the server, not of the board"
    For firmware, use `step hot-spots --profile 3` on a virtual board. For a tool on the board, use `step packets --ssh "..."`. `memcheck`, `helgrind`, and `massif` make a program many times slower, so set `--timeout`, and do not use them for tests of time.

!!! danger "Packets can contain secrets"
    `tcpdump` and `usbmon` record everything on the server while the step runs, also the data of others. The `.pcap` file stays in the result folder and is never published.

## Set Up the Tools

<br/>

```bash
sudo apt install linux-tools-generic valgrind strace ltrace gdb time procps tcpdump
```

`tcpdump` needs a permission to capture. This lets every user of the server capture all of its packets, so do it only on a development server:

```bash
sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"
```

`usbmon` also needs the kernel module, and access to its devices:

```bash
sudo modprobe usbmon
sudo setfacl -m "u:$USER:r" /dev/usbmon*       # until the next restart
```

A tool that is missing or has no permission makes the step fail, and the log shows the reason.

On WSL, the command `perf` complains about the kernel. This server finds the program behind it by itself.

!!! warning "Permission"
    `perf` can usually profile only your own processes. If it is refused, check `/proc/sys/kernel/perf_event_paranoid`.

!!! success "Next"
    Run builds and tests in parallel with a [Pipeline](pipeline.md).

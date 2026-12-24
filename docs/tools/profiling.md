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

## Set Up perf

<br/>

```bash
sudo apt install "linux-tools-$(uname -r)"
```

!!! warning "Permission"
    `perf` can usually profile only your own processes. If it is refused, check `/proc/sys/kernel/perf_event_paranoid`.

!!! success "Next"
    Run builds and tests in parallel with a [Pipeline](pipeline.md).

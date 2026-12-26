# Profiler

<br/>

!!! abstract "Profiler"
    Find out where **firmware** and **Linux processes** spend their time, and which processes use the most memory.
    To find out what is **wrong** instead of slow, use the [Test Tools](test-tools.md).

```mermaid
flowchart LR
    FW["Firmware on a real <br/> or virtual board"] --> PF["profile_firmware"]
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

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Profiler** | A program that measures where another program spends its time or memory |
    | **Sample** | One look at the processor: which function runs right now? Many samples give the share of each function |
    | **Hot spot** | A function that needs much of the time |
    | **Program counter** | The register with the address of the running instruction |
    | **ELF file** | The built firmware with the names of its functions |
    | **Heap** | The memory that a program asks for while it runs |
    | **PID** | The number of a running Linux process |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **Guesses are often wrong** | The slow function is often not the one that looks complicated |
    | **Only a hot spot is worth the work** | Making a function with 1% of the time twice as fast saves 0.5% |
    | **A board has no spare time** | Firmware that computes too long misses data on the UART, or a deadline |

## Overview

<br/>

| Group | Question | Profiler |
|---|---|---|
| **[Firmware Profilers](#firmware-profilers)** | **Which function of the firmware needs the time?** | [profile_firmware](#profile_firmware) |
| **[Program Profilers](#program-profilers)** | **Which function of a program needs the time?** | [perf](#perf) |
|  | **How long does it take, and how much memory does it need?** | [time](#time) |
|  | **Who asks for the memory?** | [massif](#massif) |
| **[Server Monitors](#server-monitors)** | **Is the whole server busy?** | [vmstat](#vmstat) |
|  | **Which process uses the most memory?** | [get_memory_usage](#get_memory_usage) |

`--with` belongs to a [step of a pipeline](../tools/pipeline.md#steps). The most important lines are in the report, and the whole output is in `run-001/profiling/`. For a program on a Linux board, use `step load --ssh "..."`.

!!! info "Blog, in Korean: Profile and trace"
    | Post | Topic |
    |---|---|
    | [Debug/Profile Tools](https://ahyuo79.blogspot.com/2015/09/debug-tool.html) | Overview of debug and profile tools |
    | [Yocto User Config 의 Profiling and Tracing](https://ahyuo79.blogspot.com/2020/04/yocto-profiling-and-tracing.html) | Profiling and tracing on an embedded Linux |
    | [ftrace 와 systrace](https://ahyuo79.blogspot.com/2020/05/ftrace-systrace.html) | Links about `ftrace` and `systrace` |
    | [Trace Compass](https://ahyuo79.blogspot.com/2019/10/trace-compass.html) | Trace Compass |
    | [Ecplise 혹은 Trace Compass 의 LTTng 이용](https://ahyuo79.blogspot.com/2020/07/ecplise-lttng-trace-compass.html) | LTTng with Trace Compass |

    All posts: [Debug-Profile](https://ahyuo79.blogspot.com/search/label/Debug-Profile) · [Debug-Trace](https://ahyuo79.blogspot.com/search/label/Debug-Trace)

## Firmware Profilers

<br/>

They look into the **target board**, real or virtual.

### profile_firmware

Shows in which functions the firmware spends its time.

| About | Details |
|---|---|
| **AI agent** | `profile_firmware` |
| **Pipeline** | `step hot-spots --profile 3`, for 3 seconds |
| Method | Looks many times at the program counter, on a real board through JTAG |
| Checked with | `CT-PROFILE-001` |

!!! example "Prompt"
    Flash hello.elf on sim-1 and show in which functions it spends its time.

!!! note "Limits"
    It needs the symbols in the ELF file. QEMU does not model cycle timing, so compare shares, not durations.

#### On a Real Board

Name the ELF file that runs on the board: `profile_firmware("Board-ESP32", 25, "/.../esp32_test.elf")`. In a pipeline, `step hot-spots --profile 25` knows it already.

| About | Details |
|---|---|
| **How** | JTAG stops the processor for a moment, reads which function runs, and lets it continue |
| How often | About 8 times a second with an ESP32, so measure for 20 seconds or more |
| Processors | An ESP32 has two; both are counted |
| **Wrong firmware** | An ESP32 tells the checksum of its firmware. If it is another build, nothing is measured, because the names would be wrong |

!!! example "Screen: hot spots of the real ESP32"
    The result of `step hot-spots --profile 10` in the pipeline `Board-ESP32`. The colors were added for this page.

    ![Shares of the functions: esp_cpu_wait_for_intr 88.6 percent, busy 10.2 percent, and two others with 0.6 percent](../imgs/profiler_hot_spots.png)

    | On the screen | Meaning |
    |---|---|
    | **`esp_cpu_wait_for_intr`** | The processor has nothing to do and waits. A high value is good: the board has time left |
    | **`busy`** | The hot spot: the function of our test firmware that computes on purpose |
    | `0.6%` | Seen in a single sample. Do not draw conclusions from it |

    `busy` uses 25% of **one** of the two processors, so about 12.5% of both. The screen shows 10.2%, because 10 seconds give only few samples. Measure longer for a better value.

!!! success "Checked on 2026-12-26"
    The test firmware works for exactly **25%** of the time in the function `busy`. `CT-PROFILE-001` measured **21% to 24%** on the real ESP32, in 4 runs with about 200 samples each. All were a little too low, so do not rely on differences of a few percent.

!!! warning "The board runs slower meanwhile"
    The shares stay right, but the times on the board do not. Ask the user first, and do not measure the timing of a signal at the same time.

## Program Profilers

<br/>

They look into **one program** of the server: its time and its memory.

### perf

Shows in which functions a program of the server spends the time of the processor.

| About | Details |
|---|---|
| **AI agent** | `get_cpu_profile` for a running process |
| **Pipeline** | `step speed --with perf ./app` |
| Use it when | The program computes too long |
| Look at everything | `perf report -i speed.perf` |
| Checked with | `CT-PROFILE-002` |

!!! tip "It waits instead of computing"
    `perf` shows only the time of the processor. If a program waits for a file or the network, use [strace](test-tools.md#strace).

!!! danger "In WSL, `perf` complains about the kernel"
    Ubuntu has no `perf` for this kernel. The server finds one that works by itself, see [Limits of WSL](../why-linux.md#limits-of-wsl).

!!! warning "Permission"
    `perf` can usually profile only your own processes. If it is refused, check `/proc/sys/kernel/perf_event_paranoid`.

### time

Gives a first overview of one program.

| About | Details |
|---|---|
| **Pipeline** | `step overview --with time ./app` |
| **Report shows** | Time, highest memory, and how often it had to wait |
| Checked with | `CT-PROFILE-004` |

### massif

Shows who asks for the memory. It is a part of `valgrind`.

| About | Details |
|---|---|
| **Pipeline** | `step heap --with massif ./app` |
| **Report shows** | Highest use of the heap, and the function that asked for it |
| Use it when | A program needs too much memory |
| Checked with | `CT-PROFILE-003`: one megabyte more is found |

!!! note "Slow"
    `massif` makes a program many times slower, so set `--timeout`, and do not use it for tests of time.

## Server Monitors

<br/>

They look at the **whole server** and all its processes. If the server is busy, a test can fail although the board is right.

### vmstat

Shows the load of the whole computer while a step runs.

| About | Details |
|---|---|
| **Pipeline** | `step load --with vmstat ./app` |
| **Report shows** | Processors, memory, and swap |
| Use it when | A program is slow only sometimes |
| Checked with | `CT-TOOL-002` |

### get_memory_usage

Lists the Linux processes that use the most memory.

| About | Details |
|---|---|
| **AI agent** | `get_memory_usage` |
| Method | Reads `/proc` |
| Next step | Give the PID to `get_cpu_profile` |

!!! info "Blog, in Korean: State of a Linux server"
    | Post | Topic |
    |---|---|
    | [Proc 기본정보 사용](https://ahyuo79.blogspot.com/2017/02/proc.html) | What is in `/proc` |
    | [Kernel dmesg 및 debug 관련정보](https://ahyuo79.blogspot.com/2016/02/kernel-message.html) | Messages of the kernel, `dmesg` |

    All posts: [Debug-Kernel](https://ahyuo79.blogspot.com/search/label/Debug-Kernel) · [Debug-Info](https://ahyuo79.blogspot.com/search/label/Debug-Info)

## In a Fixture

<br/>

`CT-PROFILE-001` measures the firmware of the board, and `CT-PROFILE-002` the test program on the server with `perf`. See [Fixtures](fixtures.md#test-tools-and-profiler-in-a-fixture).

## Setup

<br/>

`lnxdev-config --check` shows what is missing, and `lnxdev-config --check --install` installs it, see [Install Tools](../install-tools.md). By hand:

```bash
sudo apt install linux-tools-generic valgrind time procps
```

A tool that is missing or has no permission makes the step fail, and the log shows the reason.

!!! success "Next"
    Connect interfaces and instruments with [Fixtures](fixtures.md), or run these steps in a [pipeline](../tools/pipeline.md).

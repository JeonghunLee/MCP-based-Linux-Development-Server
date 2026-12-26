# Profiler

<br/>

!!! abstract "Profiler"
    Find out where **firmware** and **Linux processes** spend their time and memory, how fast the **network** is, and what is slow when a computer **starts**.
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
    | **Task** | A part of the firmware that FreeRTOS runs in turn with others |
    | **Throughput** | How much data arrives in a second |
    | **Jitter** | How irregular the packets arrive |
    | **Service** | A program that systemd starts in the background, such as the network |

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
|  | **How much time does each task need?** | [FreeRTOS](#freertos) |
| **[Program Profilers](#program-profilers)** | **Which function of a program needs the time?** | [perf](#perf) |
|  | **How often is each function called, and how long does it take?** | [gprof](#gprof), [uftrace](#uftrace) |
|  | **How many instructions does each function need?** | [callgrind](#callgrind) |
|  | **How long does it take, and how much memory does it need?** | [time](#time) |
|  | **Who asks for the memory?** | [massif](#massif) |
| **[Server Monitors](#server-monitors)** | **Is the whole server busy?** | [vmstat](#vmstat) |
|  | **Which process uses the most memory?** | [get_memory_usage](#get_memory_usage) |
| **[Network Profilers](#network-profilers)** | **How fast is the network, and is something lost?** | [iperf3](#iperf3) |
| **[Boot Profilers](#boot-profilers)** | **What is slow when the computer starts?** | [bootchart](#bootchart) |

These are **Planned**, and are not ready:

| Profiler | Question | Status |
|---|---|---|
| `cyclictest` | How late does Linux react in the worst case? | **Planned** |
| `fio` | How fast is the disk or the flash memory? | **Planned** |
| `pidstat`, `iostat` | Which process loads the processor and the disk over time? | **Planned** |
| `ftrace`, LTTng | What happens inside the kernel, and when? | **Planned**: needs an administrator |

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

### FreeRTOS

Shows how much time each **task** of the firmware needs. FreeRTOS measures it itself, so no JTAG is needed.

| About | Details |
|---|---|
| **How** | The firmware reads the counters of FreeRTOS twice, with 2 seconds between, and sends the difference through the UART |
| Settings of the firmware | `CONFIG_FREERTOS_USE_TRACE_FACILITY` and `CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS` |
| Checked with | `CT-ESP32-005`: the task `work` needs a quarter of one processor. **Passed** on the real ESP32 on 2026-12-26: 25.0% |

| | FreeRTOS | [profile_firmware](#profile_firmware) |
|---|---|---|
| **Shows** | Tasks | Functions |
| Needs | A setting in the firmware | JTAG and the ELF file |
| Board meanwhile | Runs almost at full speed | Is stopped again and again |

!!! success "Checked on 2026-12-26"
    Both profilers looked at the same firmware on the real ESP32. The task `work` runs the function `busy` for exactly 25% of the time:

    | Profiler | Measured |
    |---|---|
    | **FreeRTOS** | 25.0% |
    | `profile_firmware`, 209 samples | 23.4% |

!!! tip "The tasks `IDLE0` and `IDLE1`"
    They run when nothing else has to be done, one on each processor. A high value is good: this processor has time left.

## Program Profilers

<br/>

They look into **one program** of the server: its time and its memory.

Five profilers show **each function**. Choose by what you need:

| Profiler | Shows for each function | How | Program meanwhile | Needs |
|---|---|---|---|---|
| **[perf](#perf)** | Share of the time | Looks 199 times a second | Almost full speed | Nothing. **Begin with it** |
| **[gprof](#gprof)** | Time, and number of calls | Counts calls, and looks 100 times a second | A little slower | `gcc -pg` |
| **[uftrace](#uftrace)** | Exact time, and number of calls | Records begin and end of each call | Slower with many short functions | `gcc -pg` |
| **[callgrind](#callgrind)** | Number of instructions | Runs the program in a simulated processor | Many times slower | Nothing |
| **[profile_firmware](#profile_firmware)** | Share of the time on the **board** | Looks through JTAG | Is stopped again and again | JTAG and the ELF file |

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

### gprof

Counts how often each function is called, and estimates its time. It comes with the compiler.

| About | Details |
|---|---|
| **Prepare** | Build **and** link the program with `gcc -pg` |
| **Pipeline** | `step functions --with gprof ./app` |
| **Report shows** | Share, seconds, and calls of each function, the slowest first |
| Use it when | A function is perhaps not slow, but called too often |
| Limits | It does not see libraries, and nothing is written when the program crashes |

### uftrace

Records the begin and the end of **every call**, so its times are exact also for a function that runs only once.

| About | Details |
|---|---|
| **Prepare** | Build the program with `gcc -pg` |
| **Pipeline** | `step functions --with uftrace ./app` |
| **Report shows** | Own time and calls of each function, and its time with the functions that it calls |
| Look at everything | `uftrace graph -d <folder>` shows who calls whom, `uftrace replay -d <folder>` every call in its order |

```text
195.100 ms big, 1 calls, 195.100 ms with the functions that it calls
44.670 ms small, 20 calls, 44.670 ms with the functions that it calls
```

This is from Server-JH: `small` needs only 2 ms, but it is called 20 times.

!!! note "`Nothing was measured`"
    The program was built without `-pg`. Clean the project first: old object files are not compiled again by themselves.

### callgrind

Counts **every instruction** of a program, for each function. It is a part of `valgrind`.

| About | Details |
|---|---|
| **Pipeline** | `step calls --with callgrind ./app` |
| **Report shows** | The number of instructions, and the functions with the most of them |
| Use it when | You compare two versions: the number is almost the same in each run, but a time is not |
| Look at everything | `callgrind_annotate <file>`, or the program KCachegrind |

!!! note "Slow"
    `callgrind` makes a program many times slower. It counts instructions and not time, so waiting is not shown: use [perf](#perf) or [strace](test-tools.md#strace) for it.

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

## Network Profilers

<br/>

They measure the **connection** between two computers.

### iperf3

Sends data as fast as possible, and measures how much arrives.

| About | Details |
|---|---|
| **Test** | `lnxdev-board-test run CT-PROFILE-007` for TCP, `CT-PROFILE-008` for UDP |
| **Result shows** | TCP: speed, and packets that were sent again. UDP: lost packets and jitter |
| Where | Both ends run inside the server. A Linux board as the other end is **Planned** |
| Fixture | None: it is a [single part](fixtures.md#a-test-without-a-fixture) |

!!! example "Screen: speed of TCP inside Server-JH"
    The picture of `CT-PROFILE-007`: 7.2 Gbit/s on average.

    ![Speed of TCP over two seconds](../imgs/profiler_iperf3.svg)

    | On the picture | Meaning |
    |---|---|
    | **Left axis** | It does not begin at 0, so the line looks less even than it is |
    | **Between 6 and 8.5 Gbit/s** | Normal inside a computer: other programs need the processor too |
    | **Deep notch** | The sender had to wait: the processor was busy, or packets were lost |

!!! question "Why measure inside the server first"
    It shows the highest speed that the server can reach. A board can never be measured faster than this, so a low value here would make each measurement of a board wrong.

!!! danger "`iperf3` fills the network"
    Everybody else in the network has almost no speed meanwhile. The tests stay inside the server, so they disturb nobody.

## Boot Profilers

<br/>

They show what a computer did **while it started**.

### bootchart

One bar for each service, from its begin until it is ready. The program `bootchart` is old: today systemd records the same, and `systemd-analyze` reads it.

| About | Details |
|---|---|
| **Test** | `lnxdev-board-test run CT-PROFILE-009` |
| **Result shows** | When the server was ready, the slowest services, and the picture |
| Is something started again? | No. It reads what systemd has recorded at the last start |
| By hand | `systemd-analyze blame`, `systemd-analyze critical-chain` |
| Fixture | None: it is a [single part](fixtures.md#a-test-without-a-fixture) |

!!! example "Screen: start of Server-JH"
    The picture of `CT-PROFILE-009`. The server was ready after 11.0 seconds.

    ![Bars of the twelve slowest services; systemd-tmpfiles-setup is the longest with 7.5 seconds](../imgs/profiler_boot_chart.svg)

    | On the picture | Meaning |
    |---|---|
    | **Left end of a bar** | The service begins |
    | **Length and number** | Seconds until it is ready |
    | **`systemd-tmpfiles-setup`** | The slowest one with 7.5 seconds: it cleans up and creates temporary files. Look here first |
    | Bars that begin only after its end | They may have waited for it |

!!! warning "A long bar is not always the reason"
    Services start at the same time. A slow one matters only if others wait for it: `systemd-analyze critical-chain` shows these.

!!! info "Blog, in Korean: Start of Linux"
    | Post | Topic |
    |---|---|
    | [bootchart](https://ahyuo79.blogspot.com/2017/03/bootchart.html) | The program `bootchart` |
    | [dmesg 와 systemd-analyze 비교](https://ahyuo79.blogspot.com/2017/04/systemd-analyze.html) | `dmesg` and `systemd-analyze` compared |
    | [Boot Time 관련 정리](https://ahyuo79.blogspot.com/2017/04/boot-speed.html) | Overview of the boot time |
    | [Linux Boot 속도개선](https://ahyuo79.blogspot.com/2016/10/linux-boot.html) | Make the start of Linux faster |

    All posts: [Debug-BootChart](https://ahyuo79.blogspot.com/search/label/Debug-BootChart) · [Linux-BootTime](https://ahyuo79.blogspot.com/search/label/Linux-BootTime)

## In a Fixture

<br/>

`CT-PROFILE-001` measures the firmware of the board, and `CT-PROFILE-002` the test program on the server with `perf`. See [Fixtures](fixtures.md#test-tools-and-profiler-in-a-fixture).

## Setup

<br/>

`lnxdev-config --check` shows what is missing, and `lnxdev-config --check --install` installs it, see [Install Tools](../install-tools.md). By hand:

```bash
sudo apt install linux-tools-generic valgrind time procps iperf3 binutils uftrace
```

A tool that is missing or has no permission makes the step fail, and the log shows the reason.

!!! success "Next"
    Connect interfaces and instruments with [Fixtures](fixtures.md), or run these steps in a [pipeline](../tools/pipeline.md).

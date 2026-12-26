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

## Ask With MCP

<br/>

| Tool | Measures | Method |
|---|---|---|
| `profile_firmware` | Functions of the firmware on a **real** or virtual board | Samples the program counter, on a real board through JTAG |
| `get_cpu_profile` | Functions of one Linux process | `perf record` and `perf report` |
| `get_memory_usage` | Resident memory of the largest Linux processes | `/proc` |

!!! example "Prompt"
    Flash hello.elf on sim-1 and show in which functions it spends its time.

!!! note "Limits of firmware profiling"
    It needs the symbols in the ELF file. QEMU does not model cycle timing, so compare shares, not durations.

### On a Real Board

Name the ELF file that runs on the board: `profile_firmware("Board-ESP32", 25, "/.../esp32_test.elf")`. In a pipeline, `step hot-spots --profile 25` knows it already.

| | |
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

## Measure in a Pipeline

<br/>

A [step of a pipeline](../tools/pipeline.md#steps) can run a program of the server with a profiler. So a run does not only tell that something is slow, but also where.

```bash
step speed --with perf ./build/host/app       # in which functions it spends its time
step heap --with massif ./build/host/app      # who asks for the most memory
step hot-spots --profile 3                    # firmware on the board, for 3 seconds
```

| `--with` | Report shows | Use it when |
|---|---|---|
| **`perf`** | The functions with the most CPU time | The program computes too long |
| `time` | Time, highest memory, and how often it had to wait | You want a first overview |
| `massif` | Highest use of the heap, and who asked for it | It needs too much memory |
| `vmstat` | Load of the whole computer meanwhile: processors, memory, swap | It is slow only sometimes |

The most important lines are in the report. The whole output is in `run-001/profiling/`, for example `speed.perf` for `perf report -i`.

!!! tip "It waits instead of computing"
    `perf` shows only CPU time. If a program waits for a file or the network, use `strace` of the [Test Tools](test-tools.md).

!!! note "Programs of the server, not of the board"
    For a program on the board, use `step load --ssh "..."`. `massif` makes a program many times slower, so set `--timeout`, and do not use it for tests of time.

## In a Fixture

<br/>

`CT-PROFILE-001` measures the firmware of the board, and `CT-PROFILE-002` the test program on the server with `perf`. See [Fixtures](fixtures.md#test-tools-and-profiler-in-a-fixture).

## Setup

<br/>

`lnxdev-config --check` shows what is missing, and `lnxdev-config --check --install` installs it, see [Checklist](../mcp-server.md#checklist-of-the-tools). By hand:

```bash
sudo apt install linux-tools-generic valgrind time procps
```

A tool that is missing or has no permission makes the step fail, and the log shows the reason. On WSL, the command `perf` complains about the kernel. This server finds the program behind it by itself.

!!! warning "Permission"
    `perf` can usually profile only your own processes. If it is refused, check `/proc/sys/kernel/perf_event_paranoid`.

!!! success "Next"
    Connect interfaces and instruments with [Fixtures](fixtures.md), or run these steps in a [pipeline](../tools/pipeline.md).

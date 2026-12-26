# MCP-based Linux Development Server

This project continues [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/), a test framework for embedded
software: each test has a Test ID, such as `CT-UART-001`, and runs without hardware (`mock`) or with it (`hil`).
This server runs the same tests for AI agents on one Linux computer, and adds shared boards, pipelines, repeated runs,
and the search for the cause of a failure.

## 1. System Architecture

<!-- --8<-- [start:architecture] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart TD
    subgraph Agent["REMOTE AI Agent: command, analysis, review"]
        A1["Claude Code"]
        A2["Codex"]
    end

    subgraph Server["Linux Development Server"]
        subgraph Access["Remote access to STDIO"]
            C1["SSH server"]
            C3["lnxdev-agent_mcp <br/> one for each connection"]
        end

        subgraph Main["MASTER"]
            MCP["MAIN MCP <br/> lnxdev-main_mcp <br/> one, always running"]
            JOBS["DEVICE STATUS <br/> who uses which board <br/> and instrument"]
            SCHED["WAITING LINE <br/> of each device <br/> first come, first served"]
            STAT["LATEST RESULTS <br/> time estimate"]
            subgraph Status["STATUS: pipeline runs and each Sub MCP"]
                J8["PIPELINE <br/> each run"]
                J1["Build"]
                J2["Profiling"]
                J3["Target Board <br/> each board"]
                J4["Debug"]
                J5["Equipment <br/> each instrument"]
                J7["Git"]
                J6["Local LLM"]
            end
            MCP --> JOBS & Status & STAT
            JOBS -->|"in use: wait"| SCHED
            SCHED -->|"free: next one"| JOBS
        end

        WD["WATCHDOG, systemd <br/> restarts the MAIN MCP <br/> when it is dead"]

        PR["PIPELINE RUNNER <br/> command, no MCP <br/> most of the work <br/> steps one after another <br/> fast repetition"]

        subgraph Mon["MONITOR MCP: planned"]
            S8["CHECK Sub MCPs, runs <br/> alive, progress, device <br/> RESTART when dead"] --> N8["systemctl <br/> /proc, /sys"]
        end

        subgraph Sub["SLAVE: each Sub MCP does single jobs with Linux native tools and answers at once"]
            subgraph M1["Build MCP"]
                S1["STATUS <br/> CI: build, unit test <br/> RTL simulation"] --> N1["make, cmake, ninja <br/> gcc, pytest <br/> iverilog, cocotb"]
            end
            subgraph M2["Profiling MCP"]
                S2["STATUS <br/> Evaluate profile <br/> CPU, memory, packets"] --> N2["perf, valgrind <br/> strace, tcpdump"]
            end
            subgraph M3["Target Board MCP: one for each board"]
                S3["STATUS <br/> CD: deploy, flash, reset <br/> CT: target test <br/> Collect logs"] --> N3["ssh, openocd <br/> pyserial <br/> cat /proc, /sys <br/> qemu-system"]
            end
            subgraph M4["Debug MCP: planned"]
                S4["STATUS <br/> GDB, registers <br/> crash dump"] --> N4["gdb-multiarch <br/> openocd"]
            end
            subgraph M5["Equipment MCP: one for each instrument"]
                S5["STATUS <br/> CT: equipment test <br/> voltage, current, waveform"] --> N5["SCPI <br/> WaveForms SDK <br/> Logic 2 API"]
            end
            subgraph M7["Git MCP: planned"]
                S7["STATUS <br/> commit, push <br/> pull request"] --> N7["git, gh"]
            end
            subgraph M6["Local LLM MCP"]
                Q6@{ shape: das, label: "JOB QUEUE <br/> FIFO or Priority" }
                Q6 --> S6["STATUS <br/> jobs, reports"] --> N6["ollama"]
            end
            subgraph M8["GitHub MCP: official"]
                S9["Issues <br/> pull requests, if allowed"] --> N9["github-mcp-server"]
            end
        end

        subgraph Virtual["MOCK: virtual board"]
            T4["QEMU <br/> Cortex-M3 <br/> firmware"]
            T5["QEMU <br/> ESP32 <br/> ESP-IDF, FreeRTOS"]
        end

        subgraph LLM["SUB AGENT"]
            L1["Local LLM, Ollama <br/> plan and register <br/> sort failures <br/> report to AI Agent"]
        end

        subgraph Store["Result storage: result / job ID"]
            R1[("Reports <br/> MOCK and HIL apart <br/> who, when, results")]
            R2[("Logs, unchanged <br/> UART <br/> profile")]
            R3[("Local LLM <br/> analysis summary")]
        end
    end

    subgraph View["FOR PEOPLE: read the results"]
        V1["MkDocs <br/> pages, pictures, history"]
        V2["GitHub Issue <br/> failure, summary"]
        V3["Report <br/> Markdown, HTML, Word"]
    end

    subgraph Interface["Test Interface"]
        I1["UART / USB / Ethernet"]
        I3["SPI / I2C / GPIO"]
        I5["FTDI (USB) <br/> UART / JTAG <br/> SPI / I2C"]
        I2["JTAG / SWD"]
        I4["SCPI <br/> Digilent / Saleae SDK"]
    end

    subgraph Target["HIL: real board, Embedded Target"]
        T1["SoC"]
        T2["MCU / RTOS"]
        T3["FPGA"]
    end

    subgraph Equipment["Test Equipment"]
        E1["Oscilloscope <br/> Logic Analyzer <br/> Digilent, Saleae"]
        E2["Power Supply <br/> Multimeter"]
    end

    Agent <-->|"SSH <br/> command / report"| C1
    C1 <-->|STDIO| C3
    Agent ==>|"1. PIPELINE <br/> through SSH"| PR
    C3 <-->|"2. SUB MCP <br/> request, answer"| MCP
    Agent -->|"GitHub MCP <br/> directly, through SSH"| S9
    N9 <-->|issues| V2
    WD <-->|"alive / restart"| MCP
    Status up3@<-->|check result| S8
    MCP <-->|"single job, answer"| Sub
    Mon -->|check, restart| Sub
    JOBS ==>|"free: go <br/> in use: wait"| PR
    Status up5@<-->|"run status, result"| PR
    PR ==> Virtual
    PR ==> Interface
    PR -->|save each run| Store
    N6 <-->|jobs / results| L1
    L1 -->|summary| R3
    Store -->|publish| V1 & V2 & V3
    N3 & N4 --> Virtual
    N3 --> I1 & I3 & I5
    N4 --> I2 & I5
    N5 --> I4
    I1 & I2 & I3 & I5 --> Target
    I4 --> Equipment
    Equipment -.->|power / measure| Target

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef testing fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A1,A2,L1 entry
    class N1,N2,N3,N4,N5,N6,N7,N8,N9 native
    class R1,R2,R3,V1,V2,V3 result
    class MCP,SCHED,JOBS,J1,J2,J3,J4,J5,J6,J7,J8,Q6,S8,WD,PR focus
    class STAT,S1,S2,S3,S4,S5,S6,S7,S9 mcp
    classDef access fill:#868e9633,stroke:#868e96,stroke-width:2px
    class C1,C3 access
    classDef up marker-end:none
    class up3,up5 up
    class I1,I2,I3,I4,I5,E1,E2 testing
    class T1,T2,T3,T4,T5 target
    style Agent fill:#1c7ed611,stroke:#1c7ed6,stroke-width:3px
    style Access fill:#868e9611,stroke:#868e96,stroke-width:2px
    style Server fill:#868e9611,stroke:#868e96,stroke-width:3px
    style LLM fill:#1c7ed611,stroke:#1c7ed6,stroke-width:3px
    style Store fill:#2f9e4411,stroke:#2f9e44,stroke-width:2px
    style View fill:#2f9e4411,stroke:#2f9e44,stroke-width:3px
    style MCP fill:#f08c0088,stroke-width:6px,font-size:22px
    style PR fill:#f08c0088,stroke-width:6px,font-size:18px
    style J8 fill:#f08c0088
    style Main fill:#f08c0022,stroke:#f08c00,stroke-width:4px
    style Sub fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Mon fill:#f08c0022,stroke:#f08c00,stroke-width:3px
    style Q6 fill:#f08c0066,stroke-width:4px
    style Status fill:#f08c0022,stroke:#f08c00,stroke-width:4px
    style M1 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M2 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M3 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M4 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M5 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M6 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M7 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M8 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style Interface fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Virtual fill:#e6498011,stroke:#e64980,stroke-width:3px,stroke-dasharray:5 5
    style Target fill:#e6498011,stroke:#e64980,stroke-width:3px
    style Equipment fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
```
<!-- --8<-- [end:architecture] -->

### 1.1 Main MCP and Sub MCP

Parts marked as **planned** do not exist yet. What already works is listed in "Available Now" of [Main MCP](docs/tools/main-mcp.md#available-now) and [Sub MCP](docs/tools/sub-mcp.md#available-now).

<!-- --8<-- [start:mcp-servers] -->
| MCP Server | Role | Area | Linux native tools |
| :--- | :--- | :--- | :--- |
| **Main MCP** | Master | **Status of every board, instrument, and pipeline**, gives each device to one job at a time, **waiting line for a device in use**, latest results, time estimates, starts the Sub MCPs, system information | - |
| **Pipeline Runner** (a command, not an MCP server) | Runner | **Most of the work**: runs a defined pipeline directly, fast and repeatedly | The tools of its steps |
| **Monitor MCP** | Slave, monitor | Checks every other Sub MCP and its devices, reports to the Main MCP, and **restarts a Sub MCP that is dead** | **Planned**; the Main MCP does it today |
| **Watchdog** (`systemd`, not an MCP server) | Watchdog | Restarts the Main MCP when it crashes or hangs; later also the Monitor MCP | `systemd` |
| Build MCP | Slave | **CI**: build and unit test. RTL simulation runs as the tests `CT-FPGA-*`; tools of its own are **planned** | What the pipeline calls, such as `make`, `cmake`, `ninja`, `gcc`, `pytest`; `iverilog` with cocotb |
| Profiling MCP | Slave | **Evaluate profile**: CPU, functions, memory, calls of the kernel, packets. `ftrace` and Wireshark are **planned** | Its MCP tools: `perf`, `/proc`. In a pipeline or a test also `valgrind`, `strace`, `ltrace`, `gprof`, `uftrace`, `vmstat`, `tcpdump` |
| Target Board MCP, one for each board | Slave | **CD**: deploy, flash, reset. **CT**: target test. **Collect logs of the board**: UART log, commands on the UART console and through SSH, `/proc`, `/sys` | `ssh`, `openocd`, `cat` for `/proc` and `/sys`, `qemu-system-arm` and `qemu-system-xtensa` for virtual boards; Python: pyserial |
| Debug MCP | Slave | GDB, registers, crash dump. Its jobs run in the Target Board MCP; a process of its own is **planned** | `gdb-multiarch`, `openocd` |
| Equipment MCP, one for each instrument | Slave | **CT**: equipment test with oscilloscope, logic analyzer, power supply, multimeter | SCPI over the network or a serial port, built in; Digilent WaveForms SDK. A Saleae is used only by the tests; MCP tools for it are **planned** |
| Git MCP | Slave | Commit, push, pull request. **Planned**; the local LLM does it today | `git`, `gh` |
| GitHub MCP, the official one of GitHub | Slave; the agent uses it directly, without the Main MCP | Issues, and pull requests if allowed | `github-mcp-server` |
| Local LLM MCP | Slave | The only one with a **job queue** (FIFO or priority): one answer takes long, and there is one model. Its jobs and reports | `ollama` |
<!-- --8<-- [end:mcp-servers] -->

<!-- --8<-- [start:agents-connect] -->
The AI agents are **remote**. The local LLM, the Main MCP, and the Sub MCPs run on the Linux development server.

**One Main MCP runs all the time** as a service. It knows which job uses which device, also while no agent is connected.

The agents speak only **STDIO**. Every connection starts its own server `lnxdev-agent_mcp` with all tools. It registers with the Main MCP through a local Unix socket what it uses. A remote agent reaches it through **SSH**: it runs `ssh`, which starts the server and carries its STDIO. SSH also does the login and the encryption, so the server opens no other port. There is no HTTP transport.

AI agents never connect to a Sub MCP directly.
<!-- --8<-- [end:agents-connect] -->

<!-- --8<-- [start:one-agent] -->
**Only one AI agent should use a project at a time**, so that two agents never change, build, or test the same files at once. The projects are `project-main` for the target board and `MCP-based-Linux-Development-Server`, the source of this server.

- Today this is a rule for the agents: they look at `git status` before they start, and change nothing if another agent has uncommitted work.
- The same pipeline or test never runs twice at once in the same folder; the Main MCP refuses it, or it waits.
- **Planned:** the Main MCP keeps the owner of a project and refuses others.
<!-- --8<-- [end:one-agent] -->

<!-- --8<-- [start:agents-sub-status] -->
`get_mcp_status` returns the status of every Sub MCP at any time, so that an agent can plan its work. `get_job_status` does the same for the runs:

| Field | Content |
| :--- | :--- |
| Status | `idle`, `pipeline` (a pipeline uses it), `busy` (an agent or a single job uses it), or `error` (a tool or a cable is missing) |
| Used by | The agent and its purpose, or the pipeline with the run and the step |
| **Waiting** | The jobs in the waiting line, the next one first |
| **Time now** | How long the run or the lock already lasts |
| **Time estimate** | The usual time, how much of it is left, and for a repeated test the time of all runs; from at least 5 earlier runs that passed |
| Start | When the next one in the waiting line probably starts |
<!-- --8<-- [end:agents-sub-status] -->

<!-- --8<-- [start:sub-mcp-status] -->
- **The status is kept in the Main MCP**, not in the Sub MCPs. So it is known also when a Sub MCP has ended:

    | Status | Meaning |
    | :--- | :--- |
    | `idle` | Nobody uses it, and nothing is missing |
    | `pipeline` | A pipeline run uses its board, instrument, or tools |
    | `busy` | An agent has reserved the device, or it does a single job |
    | `error` | A tool or a device is missing; with the reason |

    - **Every board has its own Target Board MCP, and every instrument its own Equipment MCP.** So a pipeline on board A does not block board B or its instruments.
<!-- --8<-- [end:sub-mcp-status] -->

<!-- --8<-- [start:status-place] -->
**The Main MCP is the one place that knows who uses what.** Every job registers there before it touches a device, and the Main MCP changes the status only there. `get_mcp_status`, `get_devices`, and `lnxdev-main_mcp status` all read this one place, so they never show different states.

- The entry holds the device, who uses it, why, since when, and until when. For a pipeline run it also has the run, for example 37 of 100, and the step.
- It is saved in a small file, so it survives a restart of the Main MCP.
- When a process ends, also after a crash, its entries are removed.
<!-- --8<-- [end:status-place] -->

<!-- --8<-- [start:scheduler] -->
**The status decides who gets a device**, and nothing else is needed:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A["Pipeline, test, <br/> or AI agent"]
    subgraph Main["MAIN MCP: one step, nobody comes in between"]
        N{"STATUS <br/> of the device <br/> idle?"}
        B["Set it to <br/> pipeline or busy"]
    end
    W@{ shape: das, label: "WAITING LINE <br/> first come, first served" }
    R["Uses the device"]
    F["Released <br/> status idle"]
    A --> N
    N -->|yes| B --> R --> F
    N -->|"no"| W
    F -->|"the first one is next"| W
    W --> N

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class A entry
    class N,W focus
    class B mcp
    class R target
    class F result
    style Main fill:#f08c0011,stroke:#f08c00,stroke-width:3px
```

- **Looking and setting are one step.** If a job first read `idle` and set `busy` afterwards, two jobs could read `idle` at the same moment and both use the board.
- **First come, first served.** Who waits keeps the place. A new job cannot overtake, not even in the moment when the device becomes free.
- **A repeated test lets others go first between two runs**, then waits up to 10 minutes for its next turn. So a test that runs overnight does not block everybody. A pipeline keeps its board until its last run, because the board has its firmware.
- An agent that calls `lock_device` does not wait: the call fails at once and says who uses the device, or who is next.
- There are no priorities. Only the **local LLM** has a queue with priorities.
<!-- --8<-- [end:scheduler] -->

<!-- --8<-- [start:two-ways] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A["AI Agent"]
    subgraph Many["1. PIPELINE: known steps that repeat, most of the work"]
        R["PIPELINE RUNNER"] --> B["build"] --> D["deploy, flash"] --> T["test"] --> K["Report"]
        T -->|"next run"| B
    end
    subgraph One["2. SUB MCP: a single new question"]
        M["MAIN MCP"] --> S["One Sub MCP"] --> K2["One answer"]
    end
    A ==> R
    A --> M

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A entry
    class R focus
    class M,S mcp
    class B,D,T native
    class K,K2 result
    style Many fill:#f08c0022,stroke:#f08c00,stroke-width:3px
    style One fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

**An AI agent works in two ways: 1. through a pipeline, 2. through the Sub MCPs.** It uses a pipeline for known steps that repeat, and a Sub MCP for a single new question. It chooses or defines the pipeline and analyzes the report, but takes no part in the steps.
<!-- --8<-- [end:two-ways] -->

<!-- --8<-- [start:pipeline-macro] -->
**A pipeline is a macro**: a list of steps that is defined before and repeats fast. Most of the work of the AI agents is a pipeline, a ready one or one that they have defined themselves:

- A whole run is **one job**. The **Pipeline Runner** runs it directly with the Linux native tools, and it does not go step by step through the Sub MCPs.
- **Its steps run strictly one after another**, in the defined order, with a pause before a step where it is needed (`--pause`). So the order is the same in every run, and no two steps use the board at the same time.
- Runs on the same board also follow one after another. Runs on different boards can go in parallel.
- **It needs no MCP.** The order is fixed, so no AI has to choose a tool in between. The runner is a command that an AI agent, a person, `cron`, or GitHub Actions can start. It only registers with the Main MCP and reports its status; the steps do not go through MCP.
- The MCP tools `run_pipeline`, `stop_pipeline`, and `get_pipeline_result` do the same with the same code, for example for an agent that has no shell. Such a run ends when the agent disconnects; a run of the command does not.
- It uses only the board and the tools of its own steps. The other Sub MCPs stay free.
- The Sub MCPs are for single jobs, for example when an agent looks deeper into a failure.
<!-- --8<-- [end:pipeline-macro] -->

<!-- --8<-- [start:no-device-lock] -->
**A lock is only a name for this status.** `lock_device` sets the device to `busy` for an agent that wants to work on it itself, for example to debug it, and `unlock_device` sets it back to `idle`. It has a time limit.

- Several Sub MCPs use the same board: while the Target Board MCP tests board A, the Debug MCP must not halt it. So the status belongs to the **device**, not to the Sub MCP.
- A person who works in a terminal, for example with `openocd`, also reserves the board first, with `lnxdev-main_mcp use`. The Main MCP cannot see work that nobody has registered.
<!-- --8<-- [end:no-device-lock] -->

<!-- --8<-- [start:mock-hil] -->
- **A board is either virtual (Mock) or real (HIL), and the results are always reported apart:**

    | | **Mock** | **HIL** (hardware in the loop) |
    | :--- | :--- | :--- |
    | Board | Virtual board in QEMU, on the server | Real board through the test interfaces |
    | Finds | Errors in the logic, the boot, and crashes of the firmware | Also errors in timing, power, drivers, peripherals, and wiring |
    | Cannot test | Exact timing, power, test equipment, peripherals of the board | - |
    | User approval | Not needed | Needed before the board is changed |
    | In parallel | Several virtual boards at the same time | One job for each board |

    - Every virtual board has its own Target Board MCP, like a real one. So status, pipelines, and reports work in the same way, and the whole system can be tried without hardware.
    - There are two kinds of virtual boards:

        | Virtual board | Runs | Tests |
        | :--- | :--- | :--- |
        | Cortex-M3 (`qemu-mps2-an385`) | Firmware without an operating system | Boot, UART, GDB, crash dump, profile |
        | ESP32 (`qemu-esp32`) | Firmware of ESP-IDF with FreeRTOS | Boot, UART, GDB |

    - A virtual board with Linux does not exist. Test applications for Linux on a real board through SSH.
    - **The Main MCP sets the type from the settings of the board:** one with `target = "qemu-..."` in `devices.toml` is Mock, every other one is HIL. Neither an agent nor the local LLM can choose or change it.
    - Every job, status, log, report, summary, and GitHub issue shows `MOCK` or `HIL`. Pass rates, statistics, and time estimates are calculated for each type and **never added together**.
    - **A test with `hil` first runs once with `mock`.** If that fails, the hardware is not touched, so a real board is not used for an error that is already known. A pipeline runs only on the board in its settings, for example `Sim-ESP32` on the virtual one and `Board-ESP32` on the real one.
    - **A Mock that passed does not mean that the hardware was tested.**
    - Comparing the results of both gives a first hint, not a proof:

        | Mock | HIL | Look first at |
        | :--- | :--- | :--- |
        | Failed | Failed or not run | The logic of the firmware |
        | Passed | Failed | Timing, drivers, power, wiring, or the board itself |
        | Failed | Passed | The virtual board, which may lack a peripheral, or the test |
<!-- --8<-- [end:mock-hil] -->

<!-- --8<-- [start:monitor-mcp] -->
**Planned:** a Sub MCP that checks the others. Today the Main MCP does the important part itself:

| Check | Today | Planned |
| :--- | :--- | :--- |
| A Sub MCP crashed or hangs | The Main MCP starts it again. A job on a board is never repeated, because it may have changed the board | The Monitor MCP does it, for all Sub MCPs |
| A tool or a cable is missing | `get_mcp_status` shows `error` with the reason | The same, all the time |
| A step makes no progress | It ends at its time limit | Shown as `stalled` |

It never opens a UART or uses an instrument, because that would disturb the running test, and it never resets a board.
<!-- --8<-- [end:monitor-mcp] -->

<!-- --8<-- [start:watchdog] -->
**A watchdog restarts the Main MCP when it is dead.** The Main MCP cannot check itself. So `systemd`, which always runs, is the watchdog:

- The Main MCP sends a sign of life to `systemd` every 2 seconds. If it is missing for 10 seconds, `systemd` ends the Main MCP and starts it again.
- **Pipelines and tests of a command go on without the Main MCP.** They are processes of their own, connect again by themselves, and keep their devices.
- **The Sub MCPs end together with the Main MCP** and start again with the next job. A single job that was running is lost, and its agent gets an error. A virtual board has to be flashed again.
- **After its restart** the Main MCP reads from its small file who uses what, and gives a device to nobody else while its process is alive. The jobs in the waiting line ask again and keep their places, because each one brings the time when it came.
<!-- --8<-- [end:watchdog] -->

<!-- --8<-- [start:time-estimates] -->
**A time estimate** comes only from earlier runs that passed:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    R[("Reports of earlier runs")]
    F{"Same work, <br/> same device, <br/> passed?"}
    N{"Enough <br/> runs?"}
    E["ESTIMATE <br/> usual time to slow time"]
    U["unknown"]
    S["Success rate only"]
    L["Time left, and <br/> START OF A WAITING JOB"]
    R --> F -->|yes, the latest| N -->|yes| E
    F -->|failed| S
    N -->|no| U
    E --> L

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class R,S result
    class F,N mcp
    class E focus
    class L entry
    class U native
```

**The time estimates come from statistics of earlier runs**, not from the local LLM:

- The Pipeline Runner measures the time of every step and saves it in the report. The statistics are calculated from these reports, so they survive a restart of the server.
- Only passed runs of the same work on the same device count, for example the same pipeline step on the same board, and only the latest ones, because the build time changes with the code. Failed runs count only for the success rate.
- An estimate is a range from the usual time to the slow time, with the number of runs behind it. With too few runs, the status says `unknown` instead of a guess.
- The next job in the waiting line starts when the run before it ends, so its start is estimated in the same way.
- A run that takes longer than the slow time is shown as `longer than usual`. It ends only at the time limits of its steps.
<!-- --8<-- [end:time-estimates] -->

<!-- --8<-- [start:sub-mcp-tools] -->
- A Sub MCP does its work with the **Linux native tools** of its area. It starts them with an argument list, never with a shell command string.
<!-- --8<-- [end:sub-mcp-tools] -->

<!-- --8<-- [start:local-llm] -->
- **The local LLM is the Sub Agent of Claude Code and Codex.** It does not only take commands: every **request** gets a **response**, and the AI agents can read its **status** (`idle`, `busy`, or `error`) at any time. It works in three steps:
    1. **Take a job:** an AI agent gives a command, which waits in the queue of the local LLM (FIFO or priority).
    2. **Plan and register:** the local LLM makes a plan, which is checked. Then it is free for the next job while the work runs. It runs nothing itself and never uses a native tool directly. Like an AI agent, it has two ways:
        - **1. Pipeline**, for known steps that repeat: it chooses the pipeline, the board, and the number of runs. The Pipeline Runner uses the native tools directly.
        - **2. Sub MCP**, for a single job such as a commit, a log, or a profile: that Sub MCP does the job. The Local LLM MCP never calls another Sub MCP itself.
    3. **Sort and report:** when the pipeline or the job ends, a new job for the summary enters the queue of the local LLM. The local LLM reads the logs of the failed runs, sorts them into groups of the same failure, summarizes the results, and reports to the AI agent that gave the command. The report has the job ID, so that the agent can check the logs. The agent reads it with `get_local_llm_report`, analyzes it, and decides what to do next.
<!-- --8<-- [end:local-llm] -->

<!-- --8<-- [start:no-deadlock] -->
**No deadlock:** a run that needs several devices, such as a board and an oscilloscope, never waits forever:

- If one of its instruments is in use, it gives back the others and tries again when it is its turn. It keeps only its board, with the firmware on it.
- A job that cannot start yet, because something else that it needs is in use, does not hold up the jobs behind it. So jobs never wait for each other in a circle.
- A run keeps its devices until its last step ends, so no other job can flash the board between its flash and its test.
- Every wait and every lock has a time limit. A device becomes free when the process that uses it ends.
<!-- --8<-- [end:no-deadlock] -->

<!-- --8<-- [start:result-folder] -->
Every pipeline, test, and build has its own folder `result/<job_id>/`, outside Git. The Pipeline Runner saves its runs there itself. A single tool such as `read_register` only returns its answer; waveforms are in `result/captures/`, and reports of the local LLM in `result/reports/`. Each folder has three separate parts:

| Part | Folder | Content |
| :--- | :--- | :--- |
| Report | `report.json`, `run-001/reports/` | The board with `MOCK` or `HIL`, the pipeline, the failure rate, and each step with its result and time. Who asked is only in the reports of the local LLM |
| Log | `run-001/build/`, `test/`, `logs/`, `profiling/` | Output of each step, UART, and profiles, unchanged |
| Analysis summary | At the end of `report.md` | What the local LLM found, marked as unverified. Only with `report = ["local-llm"]` or `delegate_work` |
<!-- --8<-- [end:result-folder] -->

<!-- --8<-- [start:result-forms] -->
People do not have to read `result/` directly. There are three forms for them:

| Form | For | Content |
| :--- | :--- | :--- |
| MkDocs | Browsing all results | [This site](https://jeonghunlee.github.io/MCP-based-Linux-Development-Server/tests/index.html): a page for each published job with its pictures, and lists of all jobs with `mock` or `hil` |
| GitHub Issue | Asking for a test and reading the answer | A comment of `lnxdev-mcp-issues`: each test, how often it failed, and a link to its page. The labels have `mode:mock` or `mode:hil` |
| Report | Sharing one job | One file: `report.md`, or HTML and Word with `lnxdev-report` |
<!-- --8<-- [end:result-forms] -->

<!-- --8<-- [start:result-safety] -->
**Nothing is published by itself.** A result goes to GitHub, and with it to the public site, only with `--publish`, with `report = ["db-branch"]`, or for a GitHub issue. Before that, network addresses, account names, host names, and the serial numbers of adapters are removed. The end of the logs is published only with `publish_details = true`, whole logs never. No program can find every secret, so do not write one into a test or a script.

A summary never replaces its log: it can be wrong, so AI agents check important facts in the log.
<!-- --8<-- [end:result-safety] -->

<!-- --8<-- [start:sub-mcp-limits] -->
- A Sub MCP does one job after another and answers at once, so agents need no queue for it. Only the Local LLM MCP has one, because an answer of the model takes long.
- Sub MCPs never call each other directly. The watchdog only restarts the Main MCP.
<!-- --8<-- [end:sub-mcp-limits] -->

## 2. Development Environment

<!-- --8<-- [start:environment] -->
| Category | Tools |
| :--- | :--- |
| OS | Ubuntu / Linux |
| AI Agent | Codex / Claude Code |
| Sub Agent | Local LLM (Ollama) |
| Remote Access | SSH |
| IDE | VS Code Remote SSH |
| Version Control | Git |
| Build | What your project uses, such as GCC, Make, CMake, Ninja |
| Cross Compilation | GCC for ARM / ESP-IDF for the ESP32 |
| Debug | GDB / OpenOCD |
| Profiling | perf / Valgrind / strace / gprof / uftrace, see [Profiler](https://jeonghunlee.github.io/MCP-based-Linux-Development-Server/test-framework/profiler.html) |
| Simulation | QEMU / Icarus Verilog / ngspice |
| Circuit Board | KiCad / Gerbv / FastHenry / FastCap / openEMS / GNU Radio / Xyce |
| Test Framework | pytest / cocotb |
| Waveform Analysis | GTKWave / Python / Digilent WaveForms / Saleae Logic 2 |
| Packets | tcpdump; Wireshark is **planned** |
| Automation | systemd / cron / GitHub Actions |
<!-- --8<-- [end:environment] -->

## 3. MCP Transport

<!-- --8<-- [start:transport] -->
| Transport | Interface |
| :--- | :--- |
| STDIO | `lnxdev-agent_mcp`, on the development server |
| SSH + STDIO | Remote agent: SSH starts `lnxdev-agent_mcp` and carries its STDIO |
<!-- --8<-- [end:transport] -->

### 3.1 Remote AI Agent and STDIO

```text
Remote AI Agent (MCP Client)
    |
    | SSH
    |
SSH Server on the Linux Development Server
    |
    | STDIO
    |
lnxdev-agent_mcp (one for each connection, all tools)
    |
    | Unix socket
    |
Main MCP (Master, one, always running: status of every device, waiting line)
    |
Pipeline Runner (most of the work) or Sub MCP (Slave, single jobs)
    |
Linux Native Tools
    |
Test Interface
    |
Embedded Target / Test Equipment
```

## 4. MCP Tool Interface

`get_system_info`, `get_job_status`, `get_job_results`, `get_mcp_status`, `get_devices`, `get_usb_adapters`, `lock_device`, `unlock_device`, `flash_firmware`, `reset_target`, `read_uart_log`, `write_uart`, `read_register`, `get_crash_dump`, `run_gdb`, `profile_firmware`, `get_cpu_profile`, `get_memory_usage`, `get_local_llm`, `ask_local_llm`, `get_local_llm_result`, `delegate_work`, `get_delegated_work`, `collect_logs`, `get_local_llm_jobs`, `get_local_llm_report`, `get_pipelines`, `build_project`, `get_build_status`, `measure_voltage`, `measure_current`, `capture_waveform`, `get_test_list`, `run_test`, `get_test_result`, `stop_test`, `run_pipeline`, `get_pipeline_result`, and `stop_pipeline` are implemented. `run_rtl_simulation` and `get_waveform` are proposed. The UART tools (pyserial) and `run_gdb` also support real boards. The other target and debug tools support a virtual QEMU board, or a real board with OpenOCD. With a real ESP32, flash, reset, registers, a breakpoint with GDB, and `profile_firmware` work. `get_crash_dump` explains only a Cortex-M, and was not tried with a real one.

| MCP | Tool |
| :--- | :--- |
| **Main MCP** | `get_system_info` |
| **Main MCP** | `get_devices` |
| **Main MCP** | `get_usb_adapters` |
| **Main MCP** | `get_job_status` |
| **Main MCP** | `get_job_results` |
| **Main MCP** | `get_mcp_status` |
| Build MCP | `build_project` |
| Build MCP | `get_build_status` |
| Target Board MCP | `flash_firmware` |
| Target Board MCP | `reset_target` |
| Target Board MCP | `read_uart_log` |
| Target Board MCP | `write_uart` |
| Debug MCP | `read_register` |
| Debug MCP | `get_crash_dump` |
| Debug MCP | `run_gdb` |
| Target Board MCP | `get_test_list` |
| Target Board MCP | `run_test` |
| Target Board MCP | `get_test_result` |
| Target Board MCP | `stop_test` |
| Equipment MCP | `measure_voltage` |
| Equipment MCP | `measure_current` |
| Equipment MCP | `capture_waveform` |
| Profiling MCP | `profile_firmware` |
| Profiling MCP | `get_cpu_profile` |
| Profiling MCP | `get_memory_usage` |
| Build MCP | `run_rtl_simulation` (proposed) |
| Build MCP | `get_waveform` (proposed) |
| **Main MCP** | `lock_device` |
| **Main MCP** | `unlock_device` |
| Pipeline Runner | `get_pipelines` |
| Pipeline Runner | `run_pipeline` |
| Pipeline Runner | `get_pipeline_result` |
| Pipeline Runner | `stop_pipeline` |
| Local LLM MCP | `get_local_llm` |
| Local LLM MCP | `ask_local_llm` |
| Local LLM MCP | `get_local_llm_result` |
| Local LLM MCP | `delegate_work` |
| Local LLM MCP | `get_delegated_work` |
| Local LLM MCP | `collect_logs` |
| Local LLM MCP | `get_local_llm_jobs` |
| Local LLM MCP | `get_local_llm_report` |

## 5. Linux Native Tool vs MCP Tool

### 5.1 Linux Native Tools

<!-- --8<-- [start:native-tools] -->
| Work | Linux native tools |
| :--- | :--- |
| Files and source code | `grep`, `find`, an editor |
| Version control | `git`, `gh` |
| Build | `make`, `cmake`, `ninja`, `gcc` |
| Unit test | `pytest` |
| Debug a program of the server | `gdb`, `strace`, `valgrind` |
| Reach a remote target | `ssh`, `scp` |
<!-- --8<-- [end:native-tools] -->

### 5.2 MCP Tools

<!-- --8<-- [start:mcp-work] -->
| Work | Why MCP |
| :--- | :--- |
| Hardware control: flash, reset, UART, registers | Only one user for each board |
| Test equipment | Only one user for each instrument |
| Validation with real hardware | The run locks what it uses |
| Shared resources and their status | One place knows what is in use |
| Work for the local LLM: CI / CD / CT, logs, profiles, summaries | One queue for all agents |
| External services, such as GitHub issues | The token stays on the server |
<!-- --8<-- [end:mcp-work] -->

## 6. Embedded Target Interface

<!-- --8<-- [start:interfaces] -->
| Interface | Function | Tried with real hardware |
| :--- | :--- | :--- |
| **USB-UART** | Console of the board, log of the firmware | **Yes**, ESP32 |
| **USB-JTAG** | Flash, reset, registers, GDB, through OpenOCD | **Yes**, ESP32 |
| SWD | The same for an ARM processor, through OpenOCD | No |
| Network, SSH | Commands on a board with Linux | No |
| USB | Transfer data with the board | No, only `mock` |
| SPI, I2C, GPIO | Tests of an FTDI adapter and a Digilent; not a connection to a board yet | Only the loopback inside the FTDI chip |
| SCPI | Power supply and multimeter | No |
| Digilent WaveForms SDK | Oscilloscope, logic analyzer, waveform generator | **Yes**, only its inputs |
| Saleae Logic 2 Automation API | Logic analyzer | No |
<!-- --8<-- [end:interfaces] -->

## 7. Test Framework

- Test Framework
    - pytest
    - cocotb
- Test Interface
    - Target Interface
    - Communication Interface
    - Hardware Abstraction
- Test Equipment
    - Oscilloscope
    - Logic Analyzer
    - Power Supply
    - Digital Multimeter
- Test Fixtures
    - Environment Setup
    - Target Initialization
    - Resource Lock
    - Environment Cleanup
- Test Validation
    - Expected Result
    - Measurement Tolerance
    - Pass / Fail Criteria
    - Regression Test
- Test Report
    - Test Result
    - Test Log
    - Measurement Data
    - Waveform Data

## 8. AI Agent Configuration

The rules for all agents are in `AGENTS.md`. Claude Code loads it through `CLAUDE.md`.

### CLAUDE.md

```markdown
@AGENTS.md
```

### Workspace

<!-- --8<-- [start:workspace] -->
```text
~/workspace/
├── project-main/              # the project for the target board (Git)
├── mcp/                       # everything that automates the boards
│   ├── configs/               # devices.toml: boards; <board>.cfg: OpenOCD; pytest.test_equipments.<name>.toml: instruments; server.toml: the server
│   ├── pipeline_runner/       # settings for all pipelines, and one folder for each pipeline
│   │   └── <name>/            # <name>.toml: settings; <name>.sh: steps; README.md
│   ├── tools/                 # programs that they use, such as toolchains and OpenOCD
│   ├── pytest/                # tests of the boards
│   │   ├── fixtures/          # combinations of interfaces and instruments
│   │   ├── test_interfaces/   # communication: uart/, usb/, jtag/, and network/, with mock/ and hil/
│   │   ├── test_equipments/   # instruments: ftdi/, digilent/, saleae/, fpga/, thermal_camera/, and wifi_sniffer/, with mock/ and hil/
│   │   └── test_cases/        # tests: test_fixture_001_uart_timing.py
│   ├── main_mcp/              # Main MCP: its socket, what is in use, and the latest results
│   └── sub_mcp/               # Sub MCPs
│       ├── build/             # Build MCP: log
│       ├── boards/            # Target Board MCP: one folder with a log for each board
│       ├── debug/             # Debug MCP (planned; its jobs run in the Target Board MCP)
│       ├── profiling/         # Profiling MCP: log
│       ├── equipment/         # Equipment MCP: one folder with a log for each instrument
│       ├── git/               # Git MCP (planned; its jobs run through the local LLM)
│       ├── monitor/           # Monitor MCP: checks the other Sub MCPs (planned)
│       └── local-llm/         # Local LLM MCP: log, queue, and history
└── result/
    ├── <job_id>/              # for example 20260115-100000-hello
    │   ├── report.json        # statistics of all runs; report.md is for people
    │   └── run-001/           # one folder for each run
    │       ├── build/
    │       ├── deploy/
    │       ├── test/
    │       ├── debug/         # GDB output and crash dumps
    │       ├── profiling/
    │       ├── logs/          # UART output
    │       └── reports/       # result of the run as JSON
    ├── reports/               # reports of the local LLM and of GitHub issues
    ├── reviews/               # reviews by the AI agents
    ├── captures/              # recorded waveforms: .svg, .csv, .mat for MATLAB, and .vcd for GTKWave
    └── drafts/                # files written by the local LLM
```

| Who | Works in | Role |
| :--- | :--- | :--- |
| AI Agent: Claude Code or Codex | `project-main` **or** the source of this server, on a work branch | Development / Analysis |
| Sub Agent (Local LLM, Ollama) | The project of the AI agent that it works for; drafts in `result/drafts` | CI/CD/CT / Logs / Git |

There are **two projects**: `project-main` in the workspace, and the source of this server, which is only in its own repository. **Each one has one AI agent at a time**. So Claude Code can work on the target while Codex works on the MCP server. In the same project the agents take turns: the next one starts when the one before has committed its work.

Each folder has **one kind of author**:

| Folder | Filled by | Why it is separate |
| :--- | :--- | :--- |
| `project-main/` | Developers and AI agents | It keeps its own structure. Its tests belong to the commit of the firmware, so an old version is tested with its own tests. With several boards, each project has its own folder next to it |
| `mcp/configs/` | The user | Internal details of the boards and instruments, so it is never in Git |
| **`mcp/pipeline_runner/`** | The user and AI agents | One folder for each pipeline, with its settings and its steps |
| `mcp/tools/` | The user | Programs that pipelines and MCPs use; they are installed, not written |
| `mcp/pytest/` | The user and AI agents | Tests of the boards that the pipelines run, and the fixtures that connect the interfaces and instruments |
| `mcp/main_mcp/`, `mcp/sub_mcp/` | The running MCPs | Nobody edits them by hand |
| `result/<job_id>/` | Pipelines and jobs | Everything about one job is in one place, also when it repeats 100 times |

The local LLM works on command of Claude Code or Codex: it runs the pipelines, collects the logs, commits, and writes the pull requests. Its drafts go to `result/drafts`. The agents analyze its reports.
<!-- --8<-- [end:workspace] -->

## 9. Security & Resource Management

| Part | Today |
| :--- | :--- |
| Login | SSH key. The server opens no port of its own |
| Hardware reservation | The Main MCP gives each device to one process at a time |
| Time limits | Every lock and every step has one |
| Outputs of instruments | Tests drive pins only with `allow_outputs = true` |
| Approval for real hardware | `--approved` in a terminal, `hil = true` for issues. An AI agent has to ask the user: the server marks the tools that change something, but does not refuse them |
| Commands | Started with an argument list, never as a shell command string. GDB allows only a fixed list |
| Logs | Pipelines and tests keep the output of each step, and the local LLM keeps its jobs. Single MCP calls are not logged |
| One agent for each project | A rule for the agents; a check by the Main MCP is **planned** |

## 10. Project Structure

| Project | Role |
| :--- | :--- |
| MCP-based-Linux-Development-Server | Linux Development MCP Server |
| AI-driven-CI-CT | Embedded Test & Validation Framework |

## 11. Component Roles

<!-- --8<-- [start:roles] -->
| Component | Role |
| :--- | :--- |
| AI Agent (Codex / Claude Code) | Command / Analysis / Difficult development / Review |
| Sub Agent (Local LLM, Ollama) | Takes jobs from its queue, registers pipelines, sorts failures, and reports to the AI agent: repeated tests, CI / CD / CT, Git, logs, and profiles |
| Linux Native Tools | Execution |
| Main MCP (Master) | Status of every board, instrument, and pipeline, and who uses it / Gives each device to one job at a time / Waiting line, first come, first served / Latest results and time estimates / Starts the Sub MCPs, again when they are dead |
| Pipeline Runner | A command without MCP that does most of the work: runs a defined pipeline directly with the Linux native tools, repeats it fast, saves the reports and logs with Mock and HIL apart, publishes them if asked, and reports to the Main MCP |
| Monitor MCP | **Planned**; the Main MCP does a part of it today. Checks every other Sub MCP and its devices, reports to the Main MCP, and restarts a Sub MCP that is dead |
| Watchdog (`systemd`) | Restarts the Main MCP when it crashes or hangs, later also the Monitor MCP |
| Sub MCP (Slave) | Runs the single jobs of one area: build, profiling, target board (one Sub MCP for each board), debug, equipment (one for each instrument), Git, local LLM. A status that each one reports itself is **planned** |
| Test Framework | Test / Validation |
| Test Interface | Connection to targets and equipment |
| Embedded Target | Device under test |
| Test Equipment | Power / Measurement |
<!-- --8<-- [end:roles] -->

## License

Copyright © 2026 Jeonghun Lee. This project is licensed under the [GNU General Public License v3.0](LICENSE) (`GPL-3.0-only`).

The firmware [wifisniffer](https://github.com/JeonghunLee/wifisniffer) is a separate project of the same author. It is not part of this repository and has its own license, the [Apache License 2.0](https://github.com/JeonghunLee/wifisniffer/blob/main/LICENSE).

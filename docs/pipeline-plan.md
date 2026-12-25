# Pipeline Plan

<br/>

!!! abstract "Pipeline Plan"
    A pipeline is a **macro**: a fixed list of steps that runs in one go, fast, and as often as needed. You and the AI agents combine the steps build, deploy, flash, power on reset, UART analysis, and SSH analysis into **as many pipelines as needed**, for example CI, CD, and CT.
    **The pipelines differ in the information that they get**: from the UART log, from commands on the UART console, or through SSH. **UART always comes first.**
    **CT goes on testing** the latest firmware until you stop it.
    This page describes the planned pipelines. For what works today, see [Pipeline](tools/pipeline.md) and [Repeat Tests](tools/repeat-tests.md). For the reasons, see [Why Use a Pipeline](tools/pipeline.md#why-use-a-pipeline).

```mermaid
flowchart LR
    P1["Build"] --> P2["Deploy"] --> P3["Flash"] --> P4["POWER ON <br/> RESET"]
    P4 -->|boot log| P5["UART analysis <br/> log, commands"]
    P5 -->|boot finished| P6["SSH analysis"]
    P6 -->|logs| P7["Local LLM <br/> sorts failures"]
    P7 -->|report| P8["AI Agent"]
    P6 -.->|"next run"| P4

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class P7,P8 entry
    class P1,P2,P3,P5,P6 result
    class P4 focus
```

## Role of the AI Agent

<br/>

An AI agent reaches the target board in **two ways**: **1. through a pipeline**, or **2. through the Sub MCPs**. It chooses the way for each task.

```mermaid
flowchart LR
    A["AI AGENT <br/> chooses the way"] -->|"1. known steps"| P["Pipeline <br/> fast repetition"]
    A -->|"2. new question"| M["Main MCP"] --> S["Sub MCP <br/> single job"]
    P --> I["Test Interface"]
    S --> I
    I --> T["Target Board"]
    I --> E["Test Equipment"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A focus
    class P,M,S,I result
    class T,E entry
```

| Phase | 1. Pipeline | 2. Sub MCP |
|---|---|---|
| Before | **Chooses** a pipeline, or **defines** one from the steps and connections of this page | Asks one question at a time |
| Approval | Shows the definition to the user before a run on a real board | Asks before each job that changes a real board |
| During the run | Does other work; it takes no part in the steps | Reads each result and decides on the next job |
| After | **Analyzes** the report: root cause, not single log lines | Changes the code, or turns the steps that helped into a pipeline |

Both ways belong together: a pipeline finds a failure, the agent looks into it through the Sub MCPs, corrects the code, and starts the pipeline again to prove the correction.

| Not the role of the AI agent | Done by |
|---|---|
| Running the steps, waiting, and counting the runs | Pipeline runner |
| Deciding pass or fail | The rules in the definition |
| Sorting failures and writing the first summary | Local LLM |
| Approving changes on a real board | The user |

## Pipeline or Sub MCP

<br/>

Most of the work of an AI agent is a pipeline: a ready one, or one that the agent has defined itself. The Sub MCPs are for single jobs in between, for example to look deeper into a failure.

| | **Pipeline** | Single job of a Sub MCP |
|---|---|---|
| Purpose | **Fast repetition** of known steps | One question that is new |
| Defined | Before the start, in a file | At the moment, by the agent |
| Runs | All steps in one go, directly with the Linux native tools | One tool, through the queues of the Sub MCP |
| Between two steps | Nothing: no queue, no Sub MCP, no language model | The agent reads the result and decides |
| Result | One report at the end; progress in between | The answer of the tool |
| Example | `ct` 100 times during the night | Read one register after a crash |

| Rule | Detail |
|---|---|
| **No MCP** | The order is fixed, so no AI has to choose a tool in between; the pipeline runner is a command |
| Who starts it | An AI agent, a person, `cron`, or GitHub Actions, all with the same command; `run_pipeline` does the same for an agent without a shell |
| One job | The runner registers a whole run with the Main MCP as one job |
| **One after another** | The steps run strictly in the defined order, and the next one starts only when the one before has ended; so every run is the same, and no two steps use the board at once |
| Several runs | One after another on the same board, in parallel on different boards |
| **Only what it needs** | A run touches only the board and tools of its own steps; all other Sub MCPs go on working |
| Sub MCPs in between | They are not called; those that belong to the pipeline change their status to `pipeline`, see [Pipelines Go First](#pipelines-go-first) |
| Same code | The runner and the Sub MCPs use the same functions for flash, UART, and measuring, so both behave in the same way |
| Main MCP | Always runs; every run registers there before its first step and waits if another run uses the same board |
| Main MCP restarts | The runner finishes its current run and keeps the result; it registers again first, and a repeated test then goes on with the next run |
| Runner dies | The Monitor MCP reports it, the run ends as `failed`, and the Sub MCPs become `idle`; the next run flashes the board first if a flash was cut off |

## Steps

<br/>

| Step | What it does | Passes when |
|---|---|---|
| Build | Builds the firmware or image | The build ends without an error |
| Deploy | Copies the image to where it is flashed from | The checksum of the copy is right |
| Flash | Writes the image to the board | The verification passes |
| **Power on reset** | Starts the UART recording, then switches the power of the board off and on | The first output appears on the UART |
| UART analysis | Checks the boot log up to the end of the boot | The expected text appears, without a panic, an error, or another reset |
| UART commands | Logs in on the serial console and runs commands, for example for `/proc` and `/sys` | Every command ends in time, and its values are within the limits |
| SSH analysis | Logs in after the boot, checks Ethernet, performance, and services, and runs the tests | The login works in time and all checks pass |

| Behavior | Detail |
|---|---|
| UART recording | Starts **before** the power on reset, so that the first lines of the boot are not lost, and goes on during the SSH analysis, so that a crash there is also in the log |
| Boot fails | The SSH analysis is skipped; the instruments are checked, see [When the UART Fails](#when-the-uart-fails) |
| Pass or fail | Decided by programs from the rules in the definition; the local LLM then sorts and explains the failures |

!!! note "Boards that differ"
    A board without Linux, such as an MCU, has no SSH analysis.
    A board without a controllable power supply uses its reset line. The report says which one was used, because a reset does not clear everything that a power cycle clears.

!!! danger "Flash and power on reset change the board"
    The user approves a run before it starts. One approval covers all runs of a repeated test.

## Information Sources

<br/>

**All information comes from the target board**, never from the development server: `/proc`, `/sys`, Ethernet, and `perf` are those of the board.
What a pipeline finds depends on **how it reaches the board**. So each source has its own pipelines, and **UART comes first**, because it works without a network and from the first moment of the boot.

```mermaid
flowchart LR
    B["TARGET BOARD"] -->|prints by itself| U1["1. UART log"] --> R1["Boot, panic, <br/> kernel messages"]
    B -->|answers on the console| U2["2. UART commands"] --> R2["/proc, /sys, <br/> any command"]
    B -->|answers over Ethernet| U3["3. SSH"] --> R3["Ethernet, perf, <br/> services"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class B entry
    class U3,R1,R2,R3 result
    class U1,U2 focus
```

| | UART log | UART commands | SSH |
|---|---|---|---|
| Needs | Only the serial line | A login on the serial console | A finished boot and a working network |
| Works when | **Always**, also during the boot and a panic | The network is down, but Linux runs | Linux and Ethernet run |
| Amount of data | Small | Small, because the line is slow | Large files and long recordings |
| Best for | Why does it not boot? Why did it crash? | What is the state while there is no network? | How fast and how healthy is the system? |

| Source | Information | Examples |
|---|---|---|
| **UART log** | Bootloader, kernel boot, driver errors, panic, watchdog reset, time of each boot phase | Recorded, no command |
| **UART commands** | CPU, memory, interrupts, temperature, clocks | `cat /proc/meminfo`, `/proc/interrupts`, `/sys/class/thermal/...` |
| | Kernel, processes, storage | `dmesg`, `ps`, `top -b -n 1`, `df`, `mount`, `lsmod` |
| | Buses and pins | `i2cdetect -l`, `lsusb`, `lspci`, `gpioinfo` |
| | Network that does not work | `ip addr`, `ip route`, `cat /sys/class/net/eth0/carrier` |
| **SSH** | Ethernet: link, speed, errors, throughput | `ethtool`, `ip -s link`, `ss`, `iperf3`, `tcpdump` |
| | Performance | `perf stat`, `perf record`, `trace-cmd`, `vmstat` |
| | Services and logs | `systemctl --failed`, `journalctl`, files with `scp` |

A command works only if it is installed on the board. The pipeline reports a missing one as `not available`, not as a failure of the board.

### UART First

| Rule | Detail |
|---|---|
| Order | UART log, then UART commands, then SSH; each one starts only when the one before has passed |
| Same information from both | Taken from the UART; SSH is for what the UART cannot do: Ethernet throughput, `perf`, large files, and long recordings |
| UART fails | The run has failed, and the SSH analysis is skipped; the [instruments](#when-the-uart-fails) are checked to find the cause |
| SSH fails | The results of the UART stay valid, and the report shows both apart |
| No UART connection | The test does not start, because a crash would not be seen; only the instruments are checked |
| Board without Ethernet or Linux | UART alone is a complete test |

### When the UART Fails

If the UART gives no output or stops, the pipeline checks the **power supply and the instruments that are connected to the board**. They work even when the board is dead.

```mermaid
flowchart LR
    F1["UART FAILS"] --> F2["Power supply <br/> voltage, current"] --> F3["Instruments <br/> reset, clock, UART pin"] --> F4["SSH login <br/> tried once"] --> F5["Report <br/> with first hint"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class F1 focus
    class F2,F3,F4 result
    class F5 entry
```

| Check | With | Look first at |
|---|---|---|
| No voltage, or a wrong one | Power supply, multimeter | Power supply settings, cable, connector |
| Voltage good, almost no current | Power supply | Reset line, boot mode, power path on the board |
| **Current too high** | Power supply | Short circuit; the pipeline switches the output off and marks the board as `error` |
| Voltage drops during the boot | Oscilloscope | Current limit, power supply too weak |
| No reset pulse or no clock | Oscilloscope, logic analyzer | Reset circuit, oscillator |
| Signal on the UART pin of the board | Logic analyzer, oscilloscope | The board works: UART adapter, cable, baud rate |
| Power good, no signal on the UART pin | Logic analyzer, oscilloscope | Bootloader, firmware, flash |

| Rule | Detail |
|---|---|
| Which instruments | The settings of the board name the instruments and channels that are connected to it |
| Not connected | The check is skipped and reported as `not connected`; the other checks go on |
| Only measuring | Nothing is changed, except that the output is switched off when the current is too high |
| Normal values | Voltage and current are also recorded in runs that pass, so that a failure can be compared with them |

### Rules for the Sources

| Rule | Reason |
|---|---|
| Only one process opens the UART and SSH connection of a board: the Target Board MCP, or the pipeline run to which it hands them over | One owner at a time, so nothing disturbs a running test |
| Log and commands share the one line, and every command gets a start and an end mark | Kernel messages appear in the middle of an answer; the marks separate both |
| The UART log is recorded in every pipeline | A crash during an SSH test appears only there |
| Long output goes through SSH | At 115200 baud, 1 MB takes about 90 seconds |
| `perf` runs in its own pipeline, not together with a timing test | Measuring slows the board down and changes the result |
| Every command is in the definition, with a time limit | Nobody sends commands into a run, so every run is the same and can be compared |
| Commands that only read are the default; one that changes the board is marked `changes = true` | The user sees it before the approval |
| Passwords and keys are never in the definition or in a log | The Main MCP reads them from a file that only it can open, and removes them from the output |

### Which Source Fails

The same check through two sources shows where to look first:

| UART log | UART commands | SSH | Look first at |
|---|---|---|---|
| Stops or panics | - | - | Bootloader, kernel, drivers, power |
| Good | No answer | No answer | System hangs, or the login service |
| Good | **Answers** | **No answer** | Ethernet: cable, PHY, driver, IP address, SSH service |
| Good | No answer | Answers | Serial console settings |
| Good | Answers | Answers | Values and performance in the results |

So when SSH fails, the pipeline automatically runs the network commands on the UART before it ends.

### Results

| Part | Content |
|---|---|
| Raw output | Every command with its source, time, exit code, and full output, unchanged |
| Values | Numbers that a program takes from the output, for example free memory, temperature, link speed, or cache misses |
| Trend | The Main MCP compares the values with earlier runs of the same board and reports, for example, memory that shrinks from run to run |
| Summary | The local LLM explains what is unusual and names the output that it read |

## Connections

<br/>

Pipelines also differ in **what is connected to the board**. A **test interface** connects the server with the board or an instrument. **Test equipment** measures the board or supplies it with power.
The settings of a board name its connections, and a pipeline can use only those.

```mermaid
flowchart LR
    R["PIPELINE"] --> I1["FTDI (USB) <br/> UART, JTAG, SPI, I2C"] --> B["Target Board"]
    R --> I2["Ethernet <br/> SSH"] --> B
    R --> I3["SCPI <br/> LAN, serial"] --> E1["Power supply <br/> multimeter"] --> B
    R --> I4["Digilent SDK <br/> Saleae API"] --> E2["Oscilloscope <br/> logic analyzer"] --> B

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class R focus
    class I1,I2,I3,I4 result
    class E1,E2,B entry
```

### Test Interface

| Connection | Linux native tools | Steps | Pipelines |
|---|---|---|---|
| **FTDI: UART** | `pyserial` | UART analysis, UART commands | `uart-log`, `uart-command` |
| FTDI: JTAG / SWD | OpenOCD, GDB | Flash, reset, registers, crash analysis | `jtag-flash`, `jtag-debug` |
| FTDI: SPI / I2C | `pyftdi`, `flashrom` | Read an ID, write a flash memory, check a sensor | `bus-check` |
| Ethernet | `ssh`, `iperf3`, `ethtool` | SSH analysis | `ssh-network`, `ssh-perf`, `ssh-status` |
| SCPI over LAN or serial | Python | Controls the power supply and other instruments | See below |

### Test Equipment

| Connection | Linux native tools | Steps | Pipelines |
|---|---|---|---|
| **Power supply** | SCPI | Power on reset, voltage, current, current limit | `power-cycle`, `power-margin`, `power-current` |
| Multimeter | SCPI | Exact voltage of one point | `rail-check` |
| **Digilent** | WaveForms SDK | Voltage during power on, reset pulse, clock, decoded UART, SPI, and I2C | `power-sequence`, `signal-check` |
| Saleae | Logic 2 Automation API | Long recordings of digital signals, protocol decoding | `bus-capture` |
| Other logic analyzers | `sigrok-cli` | Same as Saleae | `bus-capture` |

### Pipelines by Connection

| Pipeline | Steps, one after another | Finds |
|---|---|---|
| `power-cycle` | Power off and on, UART analysis; many times | Boots that fail only sometimes |
| `power-margin` | Set a voltage, power on reset, UART analysis; then the next voltage | The range of voltages in which the board boots |
| `power-current` | Power on reset, measure the current in each boot phase | Short circuit, high current in standby |
| `jtag-debug` | Reset through JTAG, run to a breakpoint, read registers | Crashes before the UART works |
| `power-sequence` | Start the recording of the oscilloscope, power on reset, compare the order of the rails | Wrong power sequence, late reset |
| `signal-check` | UART command that starts a signal, measure it | Wrong clock, wrong pin, bad level |
| `bus-check` | UART command that uses SPI or I2C, record the bus, compare both | Driver or wiring |
| **`board-health`** | Power supply, UART, then Ethernet: every connection once | Which connection is broken |

| Rule | Detail |
|---|---|
| Combine | A pipeline can use several connections, for example the power supply for power on and the UART for the result; the steps still run one after another |
| Recording | An instrument that records during the next steps is started by one step and read by a later one |
| Not connected | A measurement without its instrument is reported as `not connected`, not as passed; a pipeline that needs it to switch the power does not start |
| In use | A run registers the board and all its instruments with the Main MCP; the Equipment MCP of each one changes to `pipeline` |
| UART first | Also here: the UART decides whether the board works, and the instruments explain why not |
| Limits | The current limit is in the settings of the board, and no pipeline can raise it |
| Serial port names | Use `/dev/serial/by-id/`, because `/dev/ttyUSB0` can change after a restart; an FTDI chip with several channels has one port for each |

!!! danger "Two connections that switch power"
    A Digilent device and a power supply can both feed the board. Only one of them may do it. Connect their grounds first.

## Pipelines

<br/>

| Pipeline | Steps | Sub MCPs with the status `pipeline` |
|---|---|---|
| `ci` | Build, unit test, RTL simulation | Build |
| `cd` | Deploy, flash, power on reset | Target Board, Equipment (power supply) |
| `ct` | UART analysis, UART commands, SSH analysis, equipment test if defined | Target Board, Equipment |
| **`full`** | `ci`, then `cd`, then `ct` | All of these |
| **`ct-loop`** | `ct` again and again, see [Continuous Test](#continuous-test) | Target Board, Equipment |
| `repeat` | Build, deploy, and flash once, then power on reset, UART analysis, and SSH analysis many times | All of these |
| **`uart-log`** | Power on reset, UART analysis | Target Board, Equipment |
| **`uart-command`** | UART commands: `/proc`, `/sys`, and others | Target Board |
| **`ssh-network`** | SSH analysis of Ethernet | Target Board |
| **`ssh-perf`** | SSH analysis with `perf` and `trace-cmd` | Target Board, Profiling |
| **`ssh-status`** | SSH analysis of services, logs, and processes | Target Board |
| `collect` | All sources, UART first | Target Board, Profiling |

`ct` is made of the source pipelines that you choose. In a continuous test every run checks the UART, and the SSH pipelines take turns after it, so that every source is checked on the same build.

These are the pipelines to start with. Add your own for each purpose:

| Example | Steps |
|---|---|
| `smoke` | Flash, power on reset, and a short UART analysis after every commit |
| `boot-time` | Power on reset many times, and the time until the login |
| `power-cycle` | Power on reset at different voltages, with the power supply |
| `cable` | `ssh-network` while the link goes down and up again |
| `release` | `full` on Mock and then on every real board |

### Pipelines Go First

When a pipeline and a single job need the same Sub MCP, **the pipeline has priority**. Its runs are short and repeat, so a single job in between would disturb the test, and waiting for the end of a run takes little time.

| Order | Work |
|---|---|
| 1 | The pipeline run that has started: it is never interrupted |
| 2 | Other pipelines, in the order in which they were started |
| 3 | The next run of a continuous test |
| 4 | Single jobs, such as reading a register or one measurement |

**All Sub MCPs that belong to the pipeline change their status to `pipeline`:**

| Step | What happens |
|---|---|
| Start of a run | The runner tells the Main MCP what it uses, and the Sub MCPs of the board, the connected instruments, and the tools change to `pipeline`; they close the UART and the instruments and hand them over |
| Status | They do nothing themselves and report `pipeline` with the pipeline, the job ID, and the run; the runner reports the step and the progress |
| Which ones | All that the steps of this run need, for the whole run: Build only if the run builds; Debug for this board, because it uses the same board; all others stay free |
| Single job | It waits in the job list with the reason, for example "used by `ct-loop`, run 37", and the expected end; a Sub MCP with the status `pipeline` refuses it |
| End of a run | The Sub MCPs take the board and the instruments back and become `idle`, also after a failure, `stop_pipeline`, or the time limit |

| Limit | Detail |
|---|---|
| A single job that already runs | Is not interrupted; the pipeline is next |
| A board that an agent has reserved with `lock_device` | Stays with the agent until `unlock_device` or the time limit |
| A single job that has waited too long | Gets **one** turn between two runs, never during a run; otherwise a continuous test would block it forever |

### Pipelines of the AI Agents

An AI agent writes a pipeline as soon as it needs the same steps more than once, instead of calling the tools one by one.

| Rule | Detail |
|---|---|
| Mock | Runs at once, without approval, if it uses only the steps of this page |
| **HIL** | The user sees the definition and approves it together with the start; this covers all repetitions of this start, but not a changed file |
| Own `command` on the server | Needs the approval of the user, also for Mock, because it runs on the development server |
| Limits | Every step and the whole run have a time limit; the current limit of the power supply is in the board settings and cannot be raised |
| Name | A pipeline of an agent cannot replace one in `test_envs/pipelines/` with the same name |
| Useful for all | It goes to `test_envs/pipelines/` after the user has reviewed it |
| Local LLM | Chooses from the pipelines and sets the number of runs, but defines none |

### Add a Pipeline

1. Create one file. The name of the file is the name of the pipeline.

    | Who defines it | Folder |
    |---|---|
    | User, for all agents | `test_envs/pipelines/` |
    | **AI agent**, for its own work | `pipelines/` in `project-main` |

    ```toml
    # test_envs/pipelines/smoke.toml (planned format)
    version = 1
    description = "Short check after every commit"
    stage = "ct"
    boards = ["sim-linux", "board-a"]    # Mock first, then HIL

    [[steps]]
    use = "flash"

    [[steps]]
    use = "power_on_reset"

    [[steps]]
    use = "uart_analysis"
    expect = "login:"
    timeout_seconds = 60

    [[steps]]
    use = "uart_command"
    command = ["cat", "/proc/meminfo"]
    values = { MemAvailable = { min_kb = 100000 } }
    timeout_seconds = 5

    [[steps]]
    use = "ssh_analysis"
    command = ["ethtool", "eth0"]
    expect = "Link detected: yes"
    timeout_seconds = 10
    ```

2. Check it with `get_pipelines`. The Main MCP reads the file without a restart.
3. Start it with the command of the runner, or with `run_pipeline`.

    ```bash
    linux-dev-pipeline run smoke --board board-a --repeat 100   # --board is planned
    ```

| Rule | Detail |
|---|---|
| Building blocks | `use` names a step from [Steps](#steps) or another pipeline, so `full` is only `ci`, `cd`, and `ct` |
| Own commands | A step can also have a `command` as an argument list, as in today's [Pipeline](tools/pipeline.md) |
| Check when reading | An unknown step or board, a missing time limit, or a pipeline that contains itself is an error; `get_pipelines` shows the reason and the pipeline does not start |
| Change during a run | A running job keeps the version that it started with |

## Continuous Test

<br/>

CI and CD run once for each new build. **While the build stays the same, only CT runs**, again and again, to find failures that happen only sometimes.

```mermaid
flowchart LR
    C1["New commit <br/> on main"] --> C2["CI <br/> build"] --> C3["CD <br/> flash"] --> C4["CT <br/> TESTS AGAIN <br/> AND AGAIN"]
    C4 -->|"same build: <br/> only CT"| C4
    C4 -->|new failure| C5["Local LLM <br/> sorts, reports"] --> C6["AI Agent <br/> root cause"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class C1,C5,C6 entry
    class C2,C3 result
    class C4 focus
```

The Main MCP compares the build before every run and starts only what is needed:

| Build | Firmware on the board | Runs |
|---|---|---|
| **Same** | Same | **CT** |
| Same | Different or unknown | CD, CT |
| New | - | CI, CD, CT |

| Term | Meaning |
|---|---|
| Same build | Same commit, uncommitted changes, build settings, and toolchain, and its CI has passed; Mock and HIL have their own builds |
| Same firmware | The checksum of the firmware that the Main MCP flashed last on this board |
| Unknown firmware | After a flash that failed or was interrupted, or after someone used the board outside the Main MCP |

This also holds for a pipeline that an agent starts, such as `full`. The report then shows CI and CD as `reused`, with the job ID of the run that did the work, and never as passed again. An agent can ask for a new build.

| Behavior | Detail |
|---|---|
| Firmware | The build of one fixed commit of `project-main`, built in a folder of its own in `result/<job_id>`, never the files that an agent is just changing; so the project does not stay reserved |
| New commit | When its CI has passed, the current run ends, CD flashes the new firmware, and the count starts again; results of different builds are never mixed |
| **Priority** | A run goes before single jobs, see [Pipelines Go First](#pipelines-go-first); the scheduler registers only one run at a time, so another pipeline can start after each run |
| Flash | Once for each build, not for each run, because flash memory wears out; again only when the firmware on the board is different or unknown |
| New failure | The local LLM compares it with the known groups; a new one is reported to the AI agent and gets its own GitHub issue |
| Known failure | Only counted in its existing issue, so that the same failure does not create hundreds of issues |
| Report | Runs, failures, and failure rate for each build, Mock and HIL apart; at an interval and at every new failure |
| Logs | Kept for every failed run; those of passed runs are deleted after some days, so that the disk does not fill up |
| Pause | After several failures in a row, for example because the board is broken; the agents are told |
| End | With `stop_pipeline`, or at the end of the time that was approved |

!!! danger "Continuous test on a real board"
    Mock runs without approval. For HIL, the user approves the board, the pipeline, and a time, for example every night from 20:00 to 07:00.
    This approval covers the runs and these flashes in this time, and nothing else.

## Mock and HIL

<br/>

The same pipelines run on a virtual board in QEMU (**Mock**) and on a real board (**HIL**). The board decides which one it is.

| Step | Mock | HIL |
|---|---|---|
| Build | Firmware or Linux image for the virtual board | Firmware for the real board |
| Deploy, flash | Loads the ELF file or the Linux image into QEMU | Copies the image and writes it to the board |
| **Power on reset** | Starts QEMU again | Switches the power off and on, or uses the reset line |
| UART analysis | Serial output of QEMU | UART of the board |
| UART commands | ARM64 board with Linux; skipped on the Cortex-M3 | Boards with a serial console |
| SSH analysis | Runs on the ARM64 board with Linux; skipped on the Cortex-M3 | Runs on boards with Linux |
| Ethernet and `perf` | Only the function: the link is virtual, and QEMU has no real CPU counters | Speed, errors, and performance of the real hardware |
| Equipment test | Skipped: there is nothing to measure | Runs if defined |

| Behavior | Detail |
|---|---|
| Order | Mock first; HIL starts only when Mock has passed, unless the agent asks for HIL alone |
| Approval | Mock needs none; HIL needs the approval of the user |
| Report | Two parts, each with its own number of runs and failures, for example `MOCK 100 of 100 passed` and `HIL 97 of 100 passed`, never one total |
| Skipped steps | Listed as `not run`, never as passed |

!!! warning "Mock does not replace HIL"
    QEMU does not reproduce exact timing, power behavior, or the peripherals of a board. A Mock that passed says nothing about them.

## Management

<br/>

| Part | Rule |
|---|---|
| Definition | One file for each pipeline, in `test_envs/pipelines/` or in the project, separate from the device settings, with a version, the steps, their time limits, and the devices |
| Run | Every start has its own job ID, status, logs, and report, and records the version of the definition; a run that fails or is stopped does not change another |
| Order | A step starts only when the steps that it needs have passed; after a failure the later steps are skipped, but logs are still collected |
| Control | With the command, or through MCP: `get_pipelines` lists the definitions, `run_pipeline` starts a run, `get_pipeline_result` returns its result, and `stop_pipeline` ends it |
| Statistics | Time and success rate are kept for each pipeline and step |

!!! warning "The approval belongs to the content"
    The Main MCP saves the checksum of an approved definition and refuses a changed one on a real board until the user approves it again.

## Repeated Tests

<br/>

Repeated tests are the main work of the local LLM.

| Who | Does |
|---|---|
| AI Agent | Gives the command, for example 100 runs on one board, and finds the root cause at the end |
| Local LLM | Plans the test and registers it, then sorts the failures and reports; it is free for other jobs while the test runs |
| Main MCP | Starts each run, counts, and calculates the failure rate, because a language model can lose count |

| Behavior | Detail |
|---|---|
| End | After a number of runs, after a time, or at the first failure |
| Progress | The agents see it at any time, for example run 37 of 100 with 2 failures |
| Results | Every run has its own number, result, and log |
| Other work | Another pipeline, or a single job that has waited too long, can use the board between two runs; the Main MCP then flashes the firmware of the test again before it goes on |
| Follow-up | The local LLM can ask for more logs or runs, within the limits that the AI agent gave |

!!! info "Available now"
    The command **`linux-dev-pipeline`** runs pipelines without MCP and repeats them. Its steps run strictly one after another: build, deploy, flash, UART log, UART commands with limits, power on reset with an SCPI power supply, SSH commands, GDB, and any command, for example a script for a Digilent device. See [Pipeline](tools/pipeline.md).
    With `--continuous`, only the tests are repeated while the source stays the same. The checks of the toolchain and of the firmware checksum on the board are planned.
    After a failure on the board, `check` steps measure with the instruments. `run_pipeline` and `delegate_work` use the same code through MCP.
    Pipelines are defined in `devices.toml` or in one file each in `test_envs/pipelines/`, both in the format of [Pipeline](tools/pipeline.md#configure).

    **Planned:** network commands on the UART after SSH has failed; steps of their own for Digilent, Saleae, SPI, and I2C; the format with `use` and `boards`, and pipelines of the AI agents with an approval of the definition; `--board`; login on the console with a password from a file; the ARM64 virtual board with Linux; the priority over single jobs, which needs the Sub MCPs. Today the Main MCP already registers every run and keeps two runs off the same board. `linux-dev-main status` shows the current step and which Sub MCPs have the status `pipeline`.

!!! success "Next"
    See how the parts work together in [System Architecture](index.md), or run a [Pipeline](tools/pipeline.md) today.

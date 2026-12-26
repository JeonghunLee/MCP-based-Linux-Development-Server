# Pipeline Runner

<br/>

!!! abstract "Pipeline Runner"
    Runs **two or more steps in order**, from the first to the last, and reports the result: build (**CI**), deploy and flash (**CD**), and test (**CT**).
    One command starts it, **without MCP** or through it. The agent analyzes only the **errors and warnings**. A single test is a job of [Pytest](../pytest_framework.md).
    [Pipeline Plan](../pipeline-plan.md) · [Repeat with GitHub Issues](repeat-tests.md)

## What Is a Pipeline

<br/>

A **pipeline** connects **at least two steps**, runs them one after another, and reports the result. Repeating it is an option.

It is a **macro**: a fixed list of steps, written once in a file and started with one command. Each step starts only when the one before has ended.

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|lnxdev-pipeline| CI["CI <br/> Build"]
    CI --> CD["CD <br/> Deploy, then flash"]
    CD --> T1["CT <br/> Test Interface <br/> UART, GDB"]
    T1 -->|only after a failure| T2["Check <br/> Test Equipment <br/> power, scripts"]
    T1 --> ISSUES["ERRORS AND <br/> WARNINGS"]
    T2 --> ISSUES
    ISSUES --> FIX["AI Agent <br/> analyzes and fixes"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT,FIX entry
    class CI,CD,T1,T2 result
    class ISSUES focus
```

| Part | What it does | Example |
|---|---|---|
| **CI** | Builds the firmware | `make` |
| **CD** | Deploys the files and flashes the board | `hello.elf` on `sim-1` |
| **CT** | Tests the running board, once or many times | Wait for `tick` on the UART |
| Check | Looks for the cause, only after a failure | Measure the supply voltage |
| **Report** | Lists errors, warnings, and the failure rate | `report.md`, `report.json` |

Not every part is needed, but one step alone is not a pipeline: the runner refuses it. Use a single job for it:

| You want | Use | Example |
|---|---|---|
| **Several steps in order**, such as build, flash, and test | Pipeline | `lnxdev-pipeline run hello` |
| The same, many times | Pipeline with the option `--repeat` | `lnxdev-pipeline run hello --repeat 10` |
| **One test, also many times** | [Board test](../pytest_framework.md) of the Target Board MCP | `lnxdev-board-test run CT-UART-001 --repeat 100` |
| Only a build | A pipeline that only builds, such as `Firmware-Size`; or `build_project` of the Build MCP, but [not with a script](sub-mcp.md#build-mcp) | |

### Why Use a Pipeline

Most work on a board is the same few steps, again and again. With single MCP tools the AI agent decides before **every step**; with a pipeline it decides **once**.

```mermaid
flowchart TB
    subgraph Tools["Single MCP tools: the agent takes part in every step"]
        direction LR
        A1["AI Agent"] --> B1["Build"] --> A2["AI Agent"] --> F1["Flash"] --> A3["AI Agent"] --> T1["Test"] --> A4["AI Agent"]
    end
    subgraph Pipe["Pipeline: the agent takes part at the start and the end"]
        direction LR
        P1["AI Agent"] --> B2["Build"] --> F2["Flash"] --> T2["TEST <br/> repeated"] --> R["REPORT"] --> P2["AI Agent"]
    end
    Tools ~~~ Pipe

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A1,A2,A3,A4,P1,P2 entry
    class B1,F1,T1,B2,F2 result
    class T2,R focus
    style Tools fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
    style Pipe fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

| Reason | What it means |
|---|---|
| **Fast repetition** | No language model between two steps, so a test can run hundreds of times, for example during the night |
| **Same order every time** | The steps run strictly one after another, so two runs can be compared |
| **Rare failures** | Many equal runs show how often a test fails, for example 3 of 100 |
| Fewer tokens | The agent reads one report with errors and warnings, not the output of every step |
| No MCP needed | An agent, a person, `cron`, or GitHub Actions starts the same command |
| Safe sharing | The board is reserved for the whole run, and nobody else can use it in between |
| Time for other work | The agent can write code while the pipeline runs |

!!! tip "When not to use one"
    For a **single new question**, such as reading one register after a crash, use the MCP tools. If you repeat the same steps, make a pipeline of them.

### Role of the AI Agent

An AI agent works in two ways, and chooses one for each task:

| | **1. Pipeline** | 2. MCP tools |
|---|---|---|
| For | Known steps, often repeated | One new question, for example after a failure |
| With | `lnxdev-pipeline`, `run_pipeline`, `delegate_work` | `lock_device`, `write_uart`, `run_gdb`, `read_register`, ... |
| The agent | Chooses or writes the pipeline, asks the user for approval, and analyzes the report | Reads each result and decides on the next step |
| Does not | Take part in the steps, count the runs, or decide pass or fail | Repeat the same steps by hand: make a pipeline of them |

## Configure

<br/>

**Each pipeline has its own folder** in `~/workspace/mcp/pipeline_runner/`, so it is managed separately. The folder, the settings, and the script have the same name:

```text
mcp/pipeline_runner/
├── pipeline_runner.toml   # settings for all pipelines
└── hello/
    ├── hello.toml         # settings of this pipeline
    ├── hello.sh           # its steps, from top to bottom
    └── README.md          # what it is for
```

These pipelines are ready; the installation adds them:

| Pipeline | What it does | Hardware |
|---|---|---|
| **`hello`** | Builds the example firmware, flashes it onto the virtual board `sim-1`, and tests it | None |
| `Mock-Tests` | Runs many Test IDs in a fixed order: connections, instruments, board | None |
| `C-Check` | CI of a small C library: build, size, unit test, memory errors, thread errors, coverage | None |
| `C-Profile` | Measures the same program with time, strace, callgrind, and massif | None |
| `Firmware-Size` | Only CI: builds the example firmware and fails when it grows too much | None |
| `Crash-Report` | A firmware crashes on purpose on `sim-1`, and GDB finds the place and the wrong address | None |
| `UART-Stress` | Short and long texts to `sim-1`, also after a pause; made for many runs | None |
| `PCB-Check` | Circuit diagram, layout, simulation, tracks, and files for the factory, in this order | None |
| `FPGA-Check` | Simulates an FPGA: one part, its connection, then all together | None |
| `Thermal-Check` | Temperatures of a circuit board, with images of an imitated camera | None |
| `Network-Speed` | TCP and UDP inside the server, and its slow services | None |
| `server-check` | Looks which programs are installed, and whether the Main MCP answers; changes nothing | None |
| `Sim-ESP32` | Builds the ESP32 firmware and tests it on a virtual ESP32, see [ESP32](esp32.md) | None |
| `Board-ESP32` | The same on the real ESP32: writes its flash, then tests it | **Real, needs an approval** |
| `Board-ESP32-Check` | Checks in less than a minute whether the real ESP32 is healthy | **Real, needs an approval** |
| `Board-ESP32-Crash` | Lets the ESP32 crash and hang on purpose; it names the cause and starts again | **Real, needs an approval** |
| `Board-ESP32-Profile` | Memory, tasks, and functions of the ESP32 | **Real, needs an approval** |
| `Board-ESP32-Radio` | An ESP32-S3 listens to the Wi-Fi of the ESP32 | **Two real boards, needs an approval** |

!!! success "Tried with the real boards"
    All five pipelines `Board-ESP32` and `Board-ESP32-...` **passed** on 2026-12-26 on `Server-JH`, one run each. See [Pipeline Results](../tests/pipeline-results.md).

!!! tip "Start with an example"
    Copy the folder of the pipeline that is closest to yours, and give the folder and its two files a new name. Pipelines for an STM32, a board with Linux, and a bench with instruments come with the [example settings](../workspace.md#example-settings).

`hello` is the simplest one, on a [Virtual Board](virtual-board.md):

```toml
# hello.toml
device = "sim-1"
firmware = "hello.elf"
```

```bash
# hello.sh
step build make                                  # CI
step flash                                       # CD
step boot --expect "tick"                        # CT
step echo --send "#" --expect "#"
step print --gdb "break print" --gdb "continue" --gdb "bt" --expect "print"
step hot-spots --profile 3
```

**You decide what is in it:** CI, CI / CD, CI / CD / CT, or only CT, with two steps or more.

| Rule | Detail |
|---|---|
| Names | Without a TOML file and a script with the name of the folder, the pipeline does not run |
| **Failure** | The first step that fails ends the script. It counts, even if the script goes on with `|| true` |
| **Number of steps** | A script with only one step is refused before it starts; one without a step fails |
| `on_failure` | A function of the script that runs once after a failure, to find its cause; it can only measure and read |
| Change | Used by the next run, without a restart; a running one keeps its version, which is also in its result folder |
| Mistake in a file | Only this pipeline cannot run; `get_pipelines` and `lnxdev-pipeline list` show the reason |

!!! danger "Who may write there"
    A script can run anything on the development server. Only files that the user has reviewed belong in `mcp/pipeline_runner/`.

### Settings

`pipeline_runner.toml` has the settings that all pipelines share. A pipeline can set them again for itself.

| Setting | For all | Meaning |
|---|---|---|
| **`tools`** | Yes | Folders with programs, such as compilers. Those of the pipeline are searched first, then the common ones |
| **`report`** | Yes | Where to report besides the result folder, see [Reports](#reports) |
| `directory` | Yes | Where the script starts |
| `timeout_seconds` | Yes | Limit of the whole script, 3600 by default |
| `device` | No | The board under test. `lnxdev-pipeline` and `delegate_work` lock it; before `run_pipeline`, the agent locks it |
| `firmware` | No | ELF file for `step flash` and for the symbols of GDB |
| `uses` | No | Instruments that the script uses besides the power supply of the board; the run locks them |
| `test_groups` | No | Your own names for several Test IDs, for example `smoke = ["CT-UART-001", "CT-USB-*"]` for `--test-id smoke` |
| `uses_hil` | No | Instruments that a Test ID or a group uses, locked only with `--fixture-mode hil`, for example `"CT-FTDI-*" = ["ft2232"]` |

### Reports

The report goes to these places after a run. A report that fails never changes the result.

| Place | When | What |
|---|---|---|
| **`result/<job_id>/`** | Always | `report.md` for people, `report.json` for agents, and all logs |
| Who started it | Always | Each step, and the result folder |
| **Main MCP** | Always | The latest 50 jobs, in `get_job_results` and `lnxdev-main_mcp status` |
| One file for people | `report = ["html"]`, `["docx"]` | `report.html` or `report.docx` for Word, with the pictures in it, see below |
| Local LLM | `report = ["local-llm"]` | A summary of the errors and warnings in `report.md`, once after the last run |
| **DB Branch on GitHub** | `report = ["db-branch"]` | The report and SVG captures, on this site as well, see [Test Results](../tests/index.md) |
| DB Branch, only for this run | `--publish` of `lnxdev-pipeline run` and `lnxdev-board-test run` | The same, without a change of the settings |
| GitHub issue | Label `test:repeat` | See [Repeat with GitHub Issues](repeat-tests.md); not in `report` yet |

`report.md` has one row for **each test** of all runs: how often it passed and failed, and between which limits its values were. The tests of `mcp/pytest/` do this by themselves. For other test programs, let them write a **JUnit** file into `$RUN_DIR/test/`:

```bash
step unit pytest --junitxml "$RUN_DIR/test/unit.xml"       # also: ctest --output-junit, gtest --gtest_output=xml:
```

One file for somebody without access to the server:

| Command | What it does |
|---|---|
| `lnxdev-report install` | Once: downloads Pandoc into `mcp/tools`, without administrator rights |
| **`lnxdev-report html`** | Writes `report.html` of the latest job |
| `lnxdev-report docx <job_id>` | Writes `report.docx` of this job |

### Steps

A step has a name and does one thing. A name can tell its stage, such as `build.kernel` or `deploy.app`; `build`, `deploy`, and `flash` do so by themselves. All others are tests. With `--continuous`, the steps of build and deploy are skipped while the source stays the same.

| Option of `step` | In the table below |
|---|---|
| No option, only a command | `command` |
| `--expect`, `--send`, `--power`, `--gdb` | The same name |
| `--uart "..."`, `--ssh "..."` | `uart_command`, `ssh_command` |
| `--profile`, `--timeout`, `--off-seconds` | `profile_seconds`, `timeout_seconds`, `off_seconds` |
| **`--pause SECONDS`**, for every step | `pause_seconds`, see [Order and Pauses](#order-and-pauses) |
| `--with perf`, `gdb`, `tcpdump`, ..., before a command | `profiler`, see [Test Tools](../test-framework/test-tools.md) and [Profiler](../test-framework/profiler.md) |
| `--min NAME=NUMBER`, `--max NAME=NUMBER` | `values` |

Scripts know the folders of `server.toml` as variables, such as `$PROJECT_DIR` and `$MCP_DIR`, and also `$DEVICE`, `$FIRMWARE`, and `$RUN_DIR`.

### Test IDs in a Pipeline

**One pipeline can run many Test IDs**, in the order that you choose. A step runs one Test ID, several with commas, or a group:

```bash
step interface lnxdev-pytest "$MCP_DIR/pytest/test_cases" --test-id "CT-UART-*,CT-JTAG-*"
step board     lnxdev-pytest "$MCP_DIR/pytest/test_cases" --test-id "CT-ESP32-001"
```

| Name | What it is | Where its results are |
|---|---|---|
| **Pipeline ID** | The name of the pipeline, for example `Mock-Tests` | [Pipeline Results](../tests/pipeline-results.md), with the Test IDs inside it |
| **Test ID** | One test, for example `CT-UART-001`; it can run alone or in several pipelines | [Pytest Results](../tests/pytest-results.md), with the Pipeline ID that ran it |

`Mock-Tests` is an example that needs no hardware: connections, then instruments, then the board.

!!! abstract "Fixtures in a pipeline"
    A Test ID with a [fixture](../test-framework/fixtures.md) is **one step**. Inside it, the fixture can use several devices at the same time, such as one board that sends and another one that listens. The next step starts when the fixture has closed all of them.
    Name every instrument of the fixture in `uses`, so that it stays reserved during the whole run.

!!! note "The USB-UART belongs to one program at a time"
    The runner keeps the USB-UART of `device` open, for `--expect` and for the log. For a step with `lnxdev-pytest`, it closes the USB-UART first and opens it again afterwards. So `--expect` and Test IDs work in the same pipeline.
    Write `lnxdev-pytest` directly in the step. Hidden in a function that `bash -c` calls, the runner does not recognize it and keeps the USB-UART.
    What the board prints during such a step is only in the log of the tests, and a later `--expect` does not see it.
    Another program that opens the USB-UART, such as `esptool`, fails in a pipeline with `device`. Leave out `device` there, and reserve the adapter with `uses = ["ft2232"]`.

### Order and Pauses

!!! abstract "Order"
    **Steps always run one after another**, from top to bottom. The runner accepts only one step at a time: the next one starts when the one before it has ended. So no two steps use the board at the same time.

!!! note "Pause"
    The time that the runner waits **before** a step starts. A board can need it, for example until its power is stable or its network is up.

```bash
step flash
step boot --pause 2 --expect "tick"              # starts 2 seconds after the flash
step echo --pause 5 --send "#" --expect "#"      # starts 5 seconds after boot has passed
```

| Rule | Detail |
|---|---|
| Without `--pause` | The next step starts at once |
| Time of the step | Does not contain the pause; the report has an own column **Pause before** |
| `timeout_seconds` of the script | Contains all pauses, so raise it for long ones |
| During a pause | The board and the instruments stay reserved, the status says `pause of 5 s before test.echo`, and the run can be stopped |
| `--interval` of `lnxdev-pipeline` | Is something else: the pause between two **runs** |

!!! tip "Pause or text?"
    When the board prints something, wait for it with `--expect`: that is as fast as the board and never too short. Use a pause only when there is nothing to wait for.

### Steps in devices.toml

The older format, with all steps in `[pipelines.<name>]` of `devices.toml`, still works. The examples in the rest of this page use it.

```toml
[pipelines.smoke]
directory = "~/workspace/project-main"
device = "sim-1"
firmware = "hello.elf"
build = { firmware = { command = ["make"] } }
test = { boot = { expect = "tick" } }
```

| Setting | Meaning |
|---|---|
| **`directory`** | Where the commands run |
| `device` | The board under test. `lnxdev-pipeline` and `delegate_work` lock it; before `run_pipeline`, the agent locks it |
| `firmware` | ELF file that is flashed after the `deploy` steps |
| `build`, `deploy`, `test` | Named steps of the stage; they run in this order, and the first failure ends the run |
| `check` | Steps that run only after a failure in `deploy` or `test`, to find its cause; they can only measure and read |

| Step | Stage | Passes when |
|---|---|---|
| `command` | Any | The command exits with 0. It can use the [names of folders](../workspace.md#folder-names), such as `{mcp}/pytest` |
| `expect` | Test | The text appears on the UART |
| `send` with `expect` | Test | The text appears after sending |
| **`uart_command`**, optionally with `expect` | Test, check | The command on the console of the board exits with 0 and its output contains the text |
| **`power`**: `"cycle"`, `"on"`, `"off"`, `"measure"` | Test; check only `"measure"` | The power supply did it, the current is within the limit, and with `expect` the text appears on the UART |
| **`ssh_command`**, optionally with `expect` | Test, check | The login works in time, the command on the board exits with 0, and its output contains the text |
| `gdb`, optionally with `expect` | Test | GDB finishes and its output contains the text |
| `profile_seconds` | Test | The firmware could be sampled: on a virtual board, or on a real one with `openocd` |

Only output that arrives **during the run** counts for `expect`. What the board printed before, for example in an earlier run, does not let a test pass.

Every step can set `pause_seconds`, the time to wait before it, and `timeout_seconds`. The default is 600 for a `command`, 60 for an `ssh_command`, and 10 for the others.

A `command`, `uart_command`, `ssh_command`, or `power` step can also check numbers with `values`:

| Example | Meaning |
|---|---|
| `values = { MemAvailable = { min = 100000 } }` | The number after `MemAvailable` in the output; the last one if there are several |
| `values = { number = { max = 85000 } }` | The first number in the output, for example of `/sys/class/thermal/thermal_zone0/temp` |
| `values = { voltage = { min = 4.8, max = 5.2 } }` | The last measured value of a `power` step; `current` works in the same way |

## Connect the Board

<br/>

Pipelines differ in what is connected to the board. Describe it once in `devices.toml`; the pipelines then use it.

### Test Interface

| Connection | Setting of the board | Steps |
|---|---|---|
| **FTDI or other USB to UART adapter** | `serial = "/dev/serial/by-id/..."` | `expect`, `send`, `uart_command` |
| **Ethernet**, for a board with Linux | `ssh = "root@board.example"` | `ssh_command` |
| **Debug probe with OpenOCD**, such as FTDI JTAG | `openocd = "board-a.cfg"`, see [OpenOCD](serial-and-gdb.md#openocd) | `flash`, `gdb` |
| Virtual board | `target = "qemu-mps2-an385"` | `expect`, `send`, `gdb`, `profile_seconds`, `power = "cycle"` |

A `uart_command` needs an open shell on the console of the board. If the board asks for a login without a password, add a step before it: `login = { send = "root\n", expect = "# " }`. Never put a password into a pipeline.

An `ssh_command` waits until the login works, for example after a boot, and then runs once. Put UART steps before it, because they still work when the network does not:

```toml
[pipelines.network]
directory = "~/workspace/project-main"
device = "board-a"

[pipelines.network.test]
boot = { power = "cycle", expect = "login:", timeout_seconds = 60 }
link = { ssh_command = ["ethtool", "eth0"], expect = "Link detected: yes" }
```

!!! warning "SSH keys"
    The login must work without a password and without a question. Log in once by hand as the account that runs the pipeline, so that the key of the board is known. Set the port and the key in `~/.ssh/config`.

### Test Equipment

| Connection | Setting | Steps |
|---|---|---|
| **Power supply with SCPI** | `scpi = "psu.example:5025"` or a serial port such as `"/dev/ttyUSB1"`; the board gets `power` | `power` |
| Digilent, Saleae, multimeter, oscilloscope | An own entry in `pytest.test_equipments.<name>.toml`, for its lock | `command` with your script, `uses`, and `values` |

```toml
# pytest.test_equipments.power_supply.toml
[equipment.psu-1]
description = "Power supply"
scpi = "psu.example:5025"
```

```toml
# pytest.test_equipments.digilent.toml
[equipment.digilent]
description = "Digilent oscilloscope and logic analyzer"
```

```toml
# devices.toml
[devices.board-a]
serial = "/dev/ttyUSB0"
openocd = "board-a.cfg"
power = { supply = "psu-1", channel = 1, max_current = 0.5 }

[pipelines.board]
directory = "~/workspace/project-main"
device = "board-a"
firmware = "app.elf"          # flashed with OpenOCD after the deploy steps

[pipelines.board.test]
boot = { power = "cycle", expect = "login:", timeout_seconds = 60 }
login = { send = "root\n", expect = "# " }
memory = { uart_command = ["cat", "/proc/meminfo"], values = { MemAvailable = { min = 100000 } } }

[pipelines.board.check]
supply = { power = "measure" }
rail = { command = ["python3", "tests/measure_rail.py"], uses = ["digilent"], values = { rail = { min = 3.2, max = 3.4 } } }
```

A real board with `openocd` is flashed with `firmware`, after the `deploy` steps. Without `openocd`, leave out `firmware` and flash it with a `deploy` command.

!!! warning "Current limit"
    `max_current` in ampere is required. If two measurements in a row are above it, the run switches the output off and fails. This check is slow, so also set the limit on the power supply itself.

!!! note "Digilent and Saleae"
    There is no step of its own for them yet. The tests [`CT-BENCH-*`](../test-framework/test-equipment.md#bench) use both, in a step such as `step signals lnxdev-pytest "$MCP_DIR/pytest" --test-id "CT-BENCH-002" --fixture-mode hil`. For a single measurement with a Digilent device see [Equipment MCP](sub-mcp.md#equipment-mcp). `tests/measure_rail.py` is your script, for example with the Digilent WaveForms SDK. It prints lines such as `rail 3.31`, and `values` checks them.

## Run a Pipeline

<br/>

In a terminal, or through an AI agent.

### Run Without MCP

`lnxdev-pipeline` runs a pipeline from a shell, `cron`, or GitHub Actions. It locks the board and the instruments itself, so do not lock them before.

| Goal | Command |
|---|---|
| Show the pipelines and all their steps | `lnxdev-pipeline list` |
| **Run one** | `lnxdev-pipeline run hello` |
| Repeat it and get the failure rate | `lnxdev-pipeline run hello --repeat 100` |
| Pause between two runs, in seconds | Add `--interval 5`, see [Speed of the Repetition](../pytest_framework.md#speed-of-the-repetition) |
| End at the first failure | Add `--stop-on-failure` |
| **Test for a time**, for example overnight | `lnxdev-pipeline run hello --minutes 480` |
| **Same build: only test again** | Add `--continuous` |
| Wait up to 10 minutes for a board or an instrument in use | Add `--wait 600` |
| Show the result on this site, which is public | Add `--publish`, see [Test Results](../tests/index.md) |
| Get the result as JSON | Add `--json` |
| **Read the result** | Open `report.md` in the result folder that is printed at the end; after `delegate_work` it also has the summary of the local LLM, marked as unverified |

With `--continuous`, a run after the first one skips build, deploy, and flash:

| Situation | Runs |
|---|---|
| **Same source, and the run before has passed** | Only the tests. A virtual board is reset first; for a real one, begin the tests with `power = "cycle"` |
| New commit, changed file, or new file that Git does not ignore | Everything |
| The run before has failed | Everything, because the board may be in a bad state |
| The folder is not in Git | Everything, every time |

| Exit code | Meaning |
|---|---|
| 0 | Every run passed |
| 1 | At least one run failed |
| 2 | Not started or stopped early, for example because the board is in use |
| 130 | Interrupted with Ctrl+C or `SIGTERM`; the commands are ended and the board is released |

!!! danger "Real hardware needs an approval"
    For a real board or instrument, the command shows the steps and asks. Without a terminal it refuses, unless `--approved` is set. **An agent may set `--approved` only after the user has approved this pipeline and the number of runs or the time.**

### Run With MCP

!!! example "Prompt"
    Lock sim-1, run the hello pipeline, and fix the errors and warnings it reports.

| Behavior | Detail |
|---|---|
| Background | `run_pipeline` returns at once, so the agent can work on something else |
| **Stop** | `stop_pipeline` ends build and test commands at once, but lets deploying and flashing finish; the run is marked `stopped` and does not count in the statistics. Stop `lnxdev-pipeline` with ++ctrl+c++ |
| Progress | For repeated runs, the status shows for example `run-037 of 100, 2 failed, test.boot` |
| Expected end | `get_job_status` and `lnxdev-main_mcp status` show the usual and the slow time, from the latest 30 passed runs with the same steps, folder, and device; with fewer than 5 runs they show nothing |
| Order | Steps run one after another; different pipelines on different devices run at the same time |
| Failure | All later steps are skipped, and the `check` steps run |
| `skipped` | The step did not run, for example because the command is not installed on the board; `failure` has the reason |
| Instruments | A run locks them itself; the agent locks only the board |
| `issues` | Lines of the logs that look like errors or warnings, errors first |
| `log` | Path of the full log of a step, for example for the [Local LLM](local-llm.md) |
| `logs/_uart.log` | What the board printed during the whole run (the last 32 KiB), also while other steps ran. If the run failed and there are errors in it, the report has a step `diagnose.uart` |
| Crash | If a test fails and the virtual board has crashed, the crash dump is added |
| End | Commands stop when the agent disconnects |

!!! tip "Keep the results"
    Set `result_dir` in `server.toml`; the installation does it. Every job then keeps its folder `<job_id>` in the shared [workspace](../workspace.md), with `report.json` for all runs and `run-001`, `run-002`, ... for the logs of each run.
    Without it, they are deleted when the agent disconnects.

!!! warning "Issues are found by keywords"
    Words such as `error`, `fault`, and `warning` mark a line. A step passes or fails by its result, not by its issues.

!!! danger "Pipelines can change real devices"
    On real hardware, agents must ask for approval before `run_pipeline`. Do not use `lnxdev-main_mcp use` for the same device inside a step: it would wait for the lock of the run.

!!! success "Next"
    Repeat a pipeline from a GitHub issue with [Repeat with GitHub Issues](repeat-tests.md). Explain a crash with [Crash Analysis](crash-analysis.md), or look closer with [Serial and GDB](serial-and-gdb.md) and [Profiler](../test-framework/profiler.md).

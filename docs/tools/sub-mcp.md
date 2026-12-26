# Sub MCP

<br/>

!!! abstract "Sub MCP"
    The **Slaves**: each one does the single jobs of one area for the [Main MCP](main-mcp.md) and keeps its own status.
    For known steps that repeat, use a [pipeline](pipeline.md) instead.

## What Is a Sub MCP

<br/>

A Sub MCP is a **specialist** for one area, such as building or debugging. It gives the Linux native tools of its area to the AI agent as MCP tools, and does **one job at a time**.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    MAIN["MAIN MCP"]
    subgraph Sub["SUB MCP: Slaves"]
        M1["Build MCP"]
        M2["Profiling MCP"]
        M3["Target Board MCP <br/> one for each board"]
        M4["Debug MCP"]
        M5["Equipment MCP <br/> one for each instrument"]
        M6["Git MCP"]
        M7["Local LLM MCP"]
        M8["GitHub MCP <br/> official"]
    end
    subgraph Native["Linux native tools"]
        N1["make, gcc, pytest"]
        N2["perf, valgrind, strace, tcpdump"]
        N3["ssh, openocd, pyserial, QEMU"]
        N4["gdb-multiarch, openocd"]
        N5["SCPI, WaveForms SDK, Logic 2 API"]
        N6["git, gh"]
        N7["ollama"]
        N8["github-mcp-server"]
    end
    AGENT["AI Agent"]
    MAIN --> M1 & M2 & M3 & M4 & M5 & M6 & M7
    M1 --> N1
    M2 --> N2
    M3 --> N3
    M4 --> N4
    M5 --> N5
    M6 --> N6
    M7 --> N7
    AGENT -->|directly| M8 --> N8

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class MAIN focus
    class M1,M2,M3,M4,M5,M6,M7,M8 mcp
    class N1,N2,N3,N4,N5,N6,N7,N8 native
    class AGENT entry
    style Sub fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Native fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

### Why Use Sub MCPs

| Reason | What it means |
|---|---|
| **A single new question** | The agent reads one register or one log, looks at the answer, and decides on the next step |
| **Clear status** | `get_mcp_status` shows which area is free, in use, or missing a tool or a cable |
| Work side by side | An area that nobody uses stays free while another one works |
| Clear results | The agent gets a short answer instead of the raw output of a tool |
| Easy to extend | A new board or instrument belongs to one area and does not change the others |

### Available Now

| Sub MCP | Area | Tools today | Shown in `get_mcp_status` |
|---|---|---|---|
| [Build MCP](#build-mcp) | CI | Yes | Yes |
| **[Target Board MCP](#target-board-mcp)** | CD, CT, logs | Yes | Yes, one for each board |
| [Debug MCP](#debug-mcp) | GDB, registers, crash dump | Yes | Yes |
| [Profiling MCP](#profiling-mcp) | CPU, memory, packets | Yes | Yes |
| [Equipment MCP](#equipment-mcp) | Instruments | Yes | Yes, one for each instrument |
| [Git MCP](#git-mcp) | Commit, push, pull request | Through the local LLM | No |
| **GitHub MCP**, see [GitHub MCP](github-mcp.md) | Issues, and pull requests if allowed | Yes, those of GitHub | No: the agent uses it directly, not through the Main MCP |
| Local LLM MCP, see [Local LLM](local-llm.md) | Connects the local LLM | Yes | Yes |
| Monitor MCP | Checks the other Sub MCPs, and restarts one that is dead | Planned; the Main MCP does it today | No |

!!! info "Processes of their own"
    The **Build MCP**, the **Profiling MCP**, the **Local LLM MCP**, and the **Target Board MCPs** and **Equipment MCPs**, one for each reserved board or instrument, are processes of their own, with their request and response queues in the Main MCP. Each one starts with its first job. The process of a board also does its debug and firmware profiling jobs.
    The Debug MCP has no process of its own, because only one process can hold the connection to a board. The Git MCP follows when it gets single tools.

### Status

What `get_mcp_status` shows today is explained in [MCP Overview](overview.md#list-of-mcp-tools). In the finished system, more is known:

--8<-- "README.md:sub-mcp-status"

### Rules

The first rule holds today. The second one describes the finished system, with a queue for every Sub MCP.

--8<-- "README.md:sub-mcp-tools"

--8<-- "README.md:sub-mcp-limits"

## The Sub MCPs

<br/>

What each one does, with which Linux tools, and what is planned.

### Build MCP

CI: build, unit test, and RTL simulation.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["BUILD MCP"]
    subgraph Do["Does"]
        D0["Build"]
        D1["Unit test"]
        D2["RTL simulation <br/> as CT-FPGA tests"]
    end
    subgraph With["Linux native tools"]
        N0["make, cmake, ninja <br/> gcc"]
        N1["pytest"]
        N2["iverilog, cocotb"]
    end
    O["Firmware, <br/> test result"]
    M --> D0 & D1 & D2
    D0 --> N0
    D1 --> N1
    D2 --> N2
    N0 & N1 & N2 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1,N2 native
    class O result
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | `build_project`, `get_build_status` |
| Planned | `run_rtl_simulation`, `get_waveform` |

`build_project` runs only the `build` steps of a [pipeline](pipeline.md), for example to check whether a change compiles. It needs no board and no lock.

!!! warning "Not for a pipeline with a script"
    `build_project` needs a pipeline that is written as a table `[pipelines.<name>.build]` in `devices.toml`. The steps of a script, such as `hello.sh`, are known only while it runs, so it is refused. All pipelines of this repository are scripts: for them, make a pipeline that only builds, such as `Firmware-Size`.

- The same pipeline never builds twice in one directory at the same time, also not while a pipeline run uses it.
- The logs are in `result/<time>-<pipeline>-build`. These builds do not count in the failure rate of the pipeline.
- The commands get the search path (`PATH`) of the agent, but none of its other environment variables.
- A build ends when the agent disconnects. If the Build MCP ends during a build, the build fails with the reason and is not repeated.

### Target Board MCP

CD and CT of one board, and its logs. **Every board has its own**, also a virtual one.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["TARGET BOARD MCP <br/> one for each board"]
    subgraph Do["Does"]
        D0["CD <br/> deploy, flash, reset"]
        D1["CT <br/> target test"]
        D2["Collect logs <br/> UART, /proc, /sys"]
    end
    subgraph With["Linux native tools"]
        N0["openocd <br/> qemu-system"]
        N1["ssh"]
        N2["pyserial"]
    end
    O["Board <br/> MOCK or HIL"]
    M --> D0 & D1 & D2
    D0 --> N0
    D1 & D2 --> N1
    D1 & D2 --> N2
    N0 & N1 & N2 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1,N2 native
    class O target
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | `flash_firmware`, `reset_target`, `read_uart_log`, `write_uart`, see [Virtual Board](virtual-board.md) and [Serial and GDB](serial-and-gdb.md) |
| **Tests** | `get_test_list`, `run_test`, `get_test_result`, `stop_test`, see [Test or Pipeline](../pytest_framework.md#test-or-pipeline) |

#### Mock and HIL

--8<-- "README.md:mock-hil"

### Debug MCP

GDB, registers, and crash dumps.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["DEBUG MCP"]
    subgraph Do["Does"]
        D0["GDB session"]
        D1["Registers, memory"]
        D2["Crash dump"]
    end
    subgraph With["Linux native tools"]
        N0["gdb-multiarch"]
        N1["openocd, QEMU"]
        N2["addr2line"]
    end
    O["Board"]
    M --> D0 & D1 & D2
    D0 --> N0
    D1 & D2 --> N1
    D2 --> N2
    N0 & N1 & N2 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1,N2 native
    class O target
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | `run_gdb`, `read_register`, `get_crash_dump`, see [Crash Analysis](crash-analysis.md) and [Serial and GDB](serial-and-gdb.md) |
| Not tried yet | The crash dump of a real Cortex-M |

### Profiling MCP

Where firmware and Linux processes spend their time.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["PROFILING MCP"]
    subgraph Do["Does"]
        D0["CPU, functions"]
        D1["Memory"]
        D2["Packets"]
    end
    subgraph With["Linux native tools"]
        N0["perf, valgrind, strace <br/> QEMU, OpenOCD"]
        N1["/proc"]
        N2["tcpdump"]
    end
    O["Profile"]
    M --> D0 & D1 & D2
    D0 --> N0
    D1 --> N1
    D2 --> N2
    N0 & N1 & N2 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1,N2 native
    class O result
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | `profile_firmware`, `get_cpu_profile`, `get_memory_usage`, see [Profiler](../test-framework/profiler.md) |
| Planned | `ftrace` with `trace-cmd`, and `tshark` |

### Equipment MCP

Measurements with one instrument. **Every instrument has its own.**

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["EQUIPMENT MCP <br/> one for each instrument"]
    subgraph Do["Does"]
        D0["Power <br/> voltage, current"]
        D1["Waveform"]
        D2["Logic signals"]
    end
    subgraph With["Linux native tools"]
        N0["SCPI"]
        N1["WaveForms SDK"]
        N2["Logic 2 API"]
    end
    O["Test equipment"]
    M --> D0 & D1 & D2
    D0 & D1 --> N0
    D1 & D2 --> N1
    D2 --> N2
    N0 & N1 & N2 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    classDef testing fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1,N2 native
    class O testing
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | `measure_voltage`, `measure_current`, `capture_waveform`. Pipelines also switch an SCPI power supply, and use other instruments with your scripts, see [Test Equipment](pipeline.md#test-equipment). Tests also use a Saleae and a multimeter, see [Bench](../test-framework/test-equipment.md#bench). |
| Planned | MCP tools for logic signals, a Saleae, and multimeters |

| Instrument | Setting in `pytest.test_equipments.<name>.toml` | Voltage | Current | Waveform |
|---|---|---|---|---|
| **Digilent**, for example Analog Discovery 2 | `digilent = "auto"`, or the serial number if there are several | Yes | No | Yes |
| Power supply with SCPI | `scpi = "psu.example:5025"` | Yes | Yes | No |

A Digilent device needs the [Adept Runtime and WaveForms](https://digilent.com/reference/software/waveforms/waveforms-3/start) for Linux. In WSL, Windows also has to pass the USB device on with [usbipd-win](https://learn.microsoft.com/windows/wsl/connect-usb); meanwhile, Windows programs cannot use it.

!!! danger "usbipd and Wireshark on the same PC"
    Wireshark can install **USBPcap**, and `usbipd` reports that the two do not work together. One PC stopped with a blue screen (`0x139`) around a `usbipd detach`. If `usbipd list` shows this warning, save your work before you attach or detach a device, or remove USBPcap first.

#### Download the Digilent packages

Digilent lets only people download them, so this step is not automatic. Get **both** files in a browser. The pages below lead to the download site of Digilent, <https://cloud.digilent.com/>:

| Package | What it does | Download page | File |
| :--- | :--- | :--- | :--- |
| **Adept Runtime** | Talks to the device over USB | [Adept Runtime](https://digilent.com/reference/software/adept/runtime-previous-versions) | `digilent.adept.runtime_2.30.1_amd64.deb` |
| **WaveForms** | Contains the SDK that the tests use | [WaveForms](https://digilent.com/reference/software/waveforms/waveforms-3/previous-versions) | `digilent.waveforms_3.25.1_amd64.deb` |

- In the list of WaveForms, take **WaveForms 3.25.1 - Linux (64-bit .deb)**. Not `.rpm`, and not **ARM 64-bit**, which is for boards such as a Raspberry Pi.
- The list of WaveForms does not contain the Adept Runtime. Get it from its own page.
- The right files contain `amd64` and end with `.deb`. A newer release is fine too.
- From Adept, take the **Runtime** for Linux 64-bit. The **Utilities** are not needed.
- From WaveForms, take the normal release, not **Beta** or **Qt5**.

!!! warning "WaveForms alone is not enough"
    WaveForms 3.25.1 requires `digilent.adept.runtime` 2.27.9 or later, and Ubuntu 22.04 or later. Without the Adept Runtime, `apt` refuses to install it.

!!! warning "Do not publish these files"
    They belong to Digilent. Link to the download page instead of passing the files on. Git ignores `*.deb` in this repository.

Leave both files in **Downloads**, and run the task [`Setup: Install Missing Tools`](../install-tools.md#download-by-hand). By hand, install them together:

```bash
sudo mkdir -p /etc/xdg/menus /usr/share/desktop-directories    # a server without a desktop does not have them
sudo apt install --no-install-recommends ./digilent.adept.runtime_*.deb ./digilent.waveforms_*.deb
lnxdev-board-test run "CT-DIGILENT-*" --fixture-mode mock      # 29 tests without the device
lnxdev-board-test run "CT-DIGILENT-*" --fixture-mode hil       # the real device; 6 tests while allow_outputs is false
```

!!! failure "`xdg-desktop-menu: No writable system menu directory found`"
    WaveForms wants to add itself to the menu of a desktop, and the server has none. Its installation then stops at the last step. Create the two folders as above, then finish it with `sudo dpkg --configure digilent.waveforms`.

!!! success "Checked with an Analog Discovery 2"
    Adept Runtime 2.30.1 and WaveForms 3.25.1 on Ubuntu 24.04 in WSL: the 6 tests that only measure passed on the real device.

!!! example "Prompt"
    Lock scope-2 and measure the voltage on channel 1. Then record channel 2 from a rising edge at 1.5 V and tell me the frequency.

Each `capture_waveform` saves files with the same name in `result/captures/`:

| File | For | Open it with |
|---|---|---|
| **`.svg`** | People: only the important part | A browser, or a report |
| `.csv` | Python, spreadsheets, and the program WaveForms | `pandas.read_csv("x.csv")` |
| `.mat` | **MATLAB**, Octave, and Python | `load("x.mat")` in MATLAB, `scipy.io.loadmat("x.mat")` in Python |
| `.vcd` | **GTKWave**, to zoom and compare signals | `gtkwave x.vcd`, after `sudo apt install gtkwave`; also on Windows |

The picture shows four periods of a repeating signal, or the place of the largest sudden change. A slow change is drawn as a whole, and a voltage that does not change gets no picture. The other files always have all samples.

The columns of the CSV file have the names that WaveForms uses for its own exports: `Time (s)`, `Channel 1 (V)`. An export of WaveForms can also have lines with `#` at the top; read it with `pandas.read_csv("x.csv", comment="#")`.

The variables in the `.mat` file are `seconds`, `channel_1_volt` and so on, and `sample_rate_hz`. For example, the spectrum of a signal:

=== "Python"

    ```python
    import numpy as np
    from scipy.io import loadmat

    data = loadmat("x.mat", squeeze_me=True)
    volts = data["channel_1_volt"]
    level = np.abs(np.fft.rfft(volts - volts.mean())) * 2 / len(volts)
    frequency = np.fft.rfftfreq(len(volts), 1 / data["sample_rate_hz"])
    print(frequency[level.argmax()], "Hz")
    ```

=== "MATLAB"

    ```matlab
    load("x.mat")
    n = numel(channel_1_volt);
    level = abs(fft(channel_1_volt - mean(channel_1_volt))) * 2 / n;
    [~, index] = max(level(1:floor(n / 2)));
    disp((index - 1) * sample_rate_hz / n + " Hz")
    ```

In a pipeline, an analysis is a step like any other, and its numbers can have limits:

```bash
step spectrum --max hz=1010 python3 analysis/spectrum.py
step spectrum --max hz=1010 matlab -batch "run('analysis/spectrum.m')"
```

#### Bench: Limits of a Board

The tests `CT-BENCH-*` switch a board on and measure it with its power supply, a Saleae logic analyzer, and other instruments with SCPI. What they measure is decided by the **limits of the board** in `devices.toml`: a test without a limit is left out of the group and named in the output.

```toml
[devices.board-a]
power = { supply = "psu-1", channel = 1, max_current = 0.5 }
equipments = ["saleae", "dmm-1"]          # locked together with the board

[devices.board-a.limits]
voltage = { min = 3.2, max = 3.4 }
D0_hertz = { min = 990, max = 1010 }
D0_first_edge = { max = 0.3 }
```

| Name of the limit | Measured with | Meaning |
|---|---|---|
| **`voltage`**, **`current`** | Power supply | At its output, after power on |
| `D0_edges`, `D0_hertz` | Saleae, digital channel 0 | Number of edges, and frequency |
| `D0_first_edge` | Saleae, digital channel 0 | Seconds from power on to the first edge, in five starts |
| `A0_min`, `A0_max` | Saleae, analog channel 0 | Lowest and highest voltage |
| `DIO1` | Digilent, digital pin 1 | Its level, 0 or 1, after the pins in `drive` of the board |
| `dmm-1` | The instrument with this name | Its answer to `query`, such as `MEAS:VOLT:DC?` |

| Instrument | Setting |
|---|---|
| Saleae | `logic2 = "127.0.0.1:10430"`: the program Logic 2 must run with its automation server on, and the package `logic2-automation` is needed |
| Digilent | In `equipments` of the board. `drive = { DIO0 = [0, 1] }` of the board gives pin 0 these levels, one after another; this needs `allow_outputs = true` |
| Multimeter | `scpi = "dmm.example:5025"` and `query = "MEAS:VOLT:DC?"` |

Set the board in `[uses_hil]` of `~/workspace/mcp/pytest/tests.toml`, then run `lnxdev-board-test run "CT-BENCH-*" --fixture-mode hil`.

!!! warning "The board is off afterwards"
    Each test switches the board off and on, and leaves it **off**. Above `max_current`, it is switched off at once.

!!! note "Tested with simulated instruments"
    The power supply and Logic 2 were simulated. No real bench has been connected yet.

#### Thermal Images of the Target Board

For the heat inspection of a PCB, `lnxdev-thermal` analyzes an image of a thermal camera: which part of the board gets how hot, where the hot spots are, and what has warmed up. It reads the CSV file that the program of the camera saves, with one temperature in °C for each pixel, so it works with every camera.

```bash
lnxdev-thermal load.csv --before idle.csv --area cpu=48,38,24,24 --limit 60 --svg board.svg
```

| Option | Result |
|---|---|
| None | `highest` with its place, `mean`, and `lowest` |
| **`--area cpu=x,y,width,height`** | `cpu`: the highest temperature of this part of the board, in pixels from the top left. Repeat it for each part |
| `--before idle.csv` | `rise` and `cpu_rise`: how much warmer it became. Camera and board must not move in between |
| `--limit 60` | `hot_spots`: the number of places above 60 °C, with a list |
| `--svg board.svg` | A picture with the areas and the hottest place |

In a pipeline, the numbers can have limits, so a board that gets too hot fails the step:

```bash
step heat --max cpu=85 --max hot_spots=1 lnxdev-thermal load.csv --area cpu=48,38,24,24 --limit 60
```

The tests `CT-THERMAL-*` in [Thermal Camera](../test-framework/test-tools.md#thermal-camera) do the same with an imitated camera, and predict the final temperature from the first minute. Taking the images from a real camera (`hil`) is not implemented yet.

!!! warning "Shiny metal looks colder than it is"
    A camera measures radiation, and bare metal radiates little. Put matte tape or paint on such a part, and compare images of the same setup.

!!! warning "These tools only measure, but opening a Digilent device can end other work"
    They never switch on a supply or drive a pin. The device is opened with the first measurement and stays open until `unlock_device`. If another program has left signals running on it, they can end at that moment. The lock does not protect against programs that do not use the Main MCP, so make sure that nobody else uses the device.

!!! danger "Limits of the inputs"
    The Analog Discovery 2 measures from -25 V to +25 V. Connect the grounds first, and never connect it to mains voltage.

!!! note "What was tested with real devices"
    The tests of the server use a simulated Digilent device and a simulated power supply. The board tests that only measure also passed on a real Analog Discovery 2. A real power supply was not tested yet.

### Git MCP

Commit, push, and pull requests.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    Q["MAIN MCP"] --> M["GIT MCP"]
    subgraph Do["Does"]
        D0["Commit"]
        D1["Push"]
        D2["Pull request, issue"]
    end
    subgraph With["Linux native tools"]
        N0["git"]
        N1["gh"]
    end
    O["GitHub"]
    M --> D0 & D1 & D2
    D0 & D1 --> N0
    D2 --> N1
    N0 & N1 --> O

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class Q entry
    class M focus
    class D0,D1,D2 mcp
    class N0,N1 native
    class O result
    style Do fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style With fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

| | Tools |
|---|---|
| **Today** | No single tools yet, and no process of its own. `delegate_work` commits and pushes, and the command `lnxdev-mcp-pr` writes pull requests, see [Local LLM](local-llm.md). |
| Planned | A Sub MCP with its own status |

## All MCP Servers

<br/>

--8<-- "README.md:mcp-servers"

!!! success "Next"
    See every tool in [MCP Overview](overview.md), or the Master in [Main MCP](main-mcp.md).

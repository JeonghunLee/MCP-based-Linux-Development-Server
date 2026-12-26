# Install Tools

<br/>

!!! abstract "Install Tools"
    The tests need programs on the server: debuggers, simulators, KiCad, drivers. Most of them are installed by **one task**. A few must be **downloaded by hand**, because their makers allow it only to people.
    First [Install and Connect](mcp-server.md) the server.

```mermaid
flowchart LR
    CHECK["CHECKLIST <br/> what is missing?"] --> AUTO["1. Automatic <br/> Ubuntu, KiCad"]
    CHECK --> HAND["2. Download by hand <br/> Digilent"]
    CHECK --> OWN["3. A way of its own <br/> ESP-IDF, PCB tools, Ollama"]
    CHECK --> PERM["4. Permission <br/> UART, tcpdump, perf"]
    HAND -->|file in Downloads| TASK["Setup: Install <br/> Missing Tools"]
    AUTO --> TASK
    TASK --> OK["Ready"]
    OWN & PERM -->|you type it| OK

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class CHECK focus
    class AUTO,TASK mcp
    class HAND,OWN,PERM entry
    class OK result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Task** | An entry of the VS Code menu **Terminal → Run Task**. Its name begins with `Setup:` |
    | **Package** | A program that Ubuntu installs and updates itself |
    | **Repository** | A place where Ubuntu finds packages. KiCad has one of its own, because that of Ubuntu is too old |
    | **`.deb` file** | A package that you download as a file |

!!! question "Why is this important"
    A test needs its programs. If one is missing, the test fails or is skipped, and this looks like a problem of the board. The checklist shows it **before** you search in the wrong place.

## Setup Tasks

<br/>

Run them in the VS Code window **on the server**:

| Order | Task | What it does | Terminal |
|---|---|---|---|
| **1** | **`Setup: Checklist`** | Shows what is there and what is missing: programs, permissions, and [the devices in the settings](#settings-and-devices). It changes nothing | `lnxdev-config --check` |
| **2** | Your browser | [Download](#download-by-hand) the files that the checklist names; only with a Digilent device | - |
| **3** | **`Setup: Install Missing Tools`** | Installs all packages, adds the repository of KiCad, and installs the downloaded files. It asks for your password | `lnxdev-config --check --install` |
| **4** | `Setup: Checklist` again | Shows what is left: [a way of its own](#a-way-of-its-own) and [permissions](#permissions) | `lnxdev-config --check` |

!!! example "Screen: the checklist of a server"
    A server in WSL with a real ESP32 and an Analog Discovery 2. The colors were added for this page.

    ![Checklist with groups of tools: all are OK, only usbmon is not possible](imgs/setup_checklist.png)

    | On the screen | Meaning |
    |---|---|
    | First column | `[x]` ready, `[ ]` something to do, `[-]` not needed or not possible here |
    | **Name** | The program or permission |
    | **State** | See the table below |
    | Last column | What you need it for. If you do not need this, you can leave it out |
    | **Below the list** | What is missing, divided into the same four kinds as this page |

!!! example "The end of the list, if something is missing"
    An example of a new server. Each part tells you what to do:

    ```text
    21 of 28 are ready or not needed.

    Automatic: the task "Setup: Install Missing Tools", or lnxdev-config --check --install
      gdb ngspice kicad

    Download by hand in a browser, then start the same task:
      Adept Runtime     digilent.adept.runtime_*amd64.deb
                        https://digilent.com/reference/software/adept/runtime-previous-versions
      WaveForms SDK     digilent.waveforms_*amd64.deb
                        https://digilent.com/reference/software/waveforms/waveforms-3/previous-versions

    With a way of its own:
      idf.py            bash scripts/setup_esp_idf.sh     # in this repository

    Permissions, which only you decide:
      sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"     # every user can then see all packets
    ```

### Settings and Devices

The second part of the list compares the settings in `mcp/configs` with what is really connected. It opens no device:

```text
Instruments in the settings
  [x] ft2232            Connected            FT2232H on ESP-Prog, 0403:6010
  [x] digilent          Connected            Analog Discovery 2, 0403:6014
  [x] wifi-sniffer      Connected            ESP32-S3 that listens to the Wi-Fi of the board on ESP32-S3-DevKitC-1, 303a:4001

Boards in the settings
  [x] sim-1             No hardware needed   Virtual UART and GDB, QEMU
  [x] Board-ESP32       Connected            USB-UART, ft2232
  [x] Board-ESP32       Connected            USB-JTAG or SWD, ft2232
```

| State | Meaning | What to do |
|---|---|---|
| `Connected` | It is in the settings, and Linux sees it | Nothing |
| **`Not connected`** | It is in the settings, but Linux does not see it | Check cable and power. In WSL, attach it again with `usbipd` |
| **`Not in the settings`** | It is connected, but nobody has described it | `lnxdev-config --write` |
| **`Wrong`** | The settings of a pipeline have a mistake | Correct the file that is named |
| `Not checked` | Only a test can tell, such as a board with `ssh` | Run a test |

### States of the Programs

| State | Meaning | What to do |
|---|---|---|
| `OK` | It is there, and this account may use it | Nothing |
| **`MISSING`** | It is not installed | See below the list how to get it |
| **`NO PERMISSION`** | It is installed, but this account may not use it | Decide yourself, then type the command at the end of the list |
| `not needed` | No device in the settings uses it | Nothing |
| `not possible` | The kernel of this server does not have it, such as `usbmon` in WSL | Use a server with Linux and without WSL |

!!! warning "Permissions are never set automatically"
    Some of them let every user of the server see all network packets or USB transfers. So the list only shows the command.

!!! danger "`usbmon` does not work in WSL"
    The kernel of WSL is built without it, and no installation changes this. The checklist shows `[-]` and `not possible`. To record USB transfers, use a computer with only Linux. All other tools of this page also work in WSL. See all [limits of WSL](why-linux.md#limits-of-wsl).

## Automatic

<br/>

`Setup: Install Missing Tools` installs all of these.

<!-- tools:automatic -->

| Group | Program | What you need it for | Package |
|---|---|---|---|
| **Base** | `git` | Versions of the projects | `git` |
|  | `ssh` | Connection to other computers and boards | `openssh-client` |
|  | `gcc` | Build programs of the server | `gcc` |
|  | `make` | Build the example firmware | `make` |
| **Virtual board** | `qemu-system-arm` | Virtual Cortex-M3 board | `qemu-system-arm` |
|  | `arm-none-eabi-as` | Its example firmware | `binutils-arm-none-eabi` |
| **Real board** | `openocd` | Flash and debug through JTAG or SWD | `openocd` |
| **Test tools** | `gdb` | Crash of a program | `gdb` |
|  | `gdb-multiarch` | Debug a board | `gdb-multiarch` |
|  | `strace` | Calls of the kernel | `strace` |
|  | `ltrace` | Calls of libraries | `ltrace` |
|  | `valgrind` | memcheck, helgrind, massif, and callgrind | `valgrind` |
|  | `tcpdump` | Network packets | `tcpdump` |
| **FPGA tools** | `iverilog` | Simulate the logic of an FPGA | `iverilog` |
| **PCB tools** | `ngspice` | Simulate an analog circuit | `ngspice` |
|  | `gerbv` | Check the files for the factory | `gerbv` |
|  | `kicad-cli` | Check a design, and make the files for the factory | `kicad` from `ppa:kicad/kicad-10.0-releases` |
| **Profilers** | `perf` | Functions that need the CPU | `linux-tools-generic` |
|  | `time` | Time and memory of a program | `time` |
|  | `vmstat` | Load of the server | `procps` |
|  | `gprof` | Time and calls of each function | `binutils` |
|  | `uftrace` | Exact time of each call of a function | `uftrace` |
|  | `systemd-analyze` | What was slow when the server started | `systemd` |
|  | `iperf3` | Speed of the network | `iperf3` |

<!-- /tools:automatic -->

## Download by Hand

<br/>

!!! warning "No program may download these"
    Digilent lets only people download them, and nobody else may publish them. So you get them in a browser. The task then finds them in your folder **Downloads** and installs them.

<!-- tools:download -->

| Group | Program | What you need it for | Download page and file |
|---|---|---|---|
| **Equipment** | `Adept Runtime` | USB connection to a Digilent device | [Open](https://digilent.com/reference/software/adept/runtime-previous-versions), `digilent.adept.runtime_*amd64.deb` |
|  | `WaveForms SDK` | Measure with a Digilent device | [Open](https://digilent.com/reference/software/waveforms/waveforms-3/previous-versions), `digilent.waveforms_*amd64.deb` |

<!-- /tools:download -->

1. Open both pages, and take the files for **Linux 64-bit** that end with `amd64.deb`. Which entry is the right one is explained in [Download the Digilent packages](tools/sub-mcp.md#download-the-digilent-packages).
2. Leave them in **Downloads**: `~/Downloads` on the server, or the folder Downloads of Windows with WSL. For another server, copy them there: `scp digilent.*.deb dev-server:Downloads/`.
3. Run `Setup: Install Missing Tools`. It checks that the files are really these packages, and installs both.

## A Way of Its Own

<br/>

<!-- tools:own -->

| Group | Program | What you need it for | How |
|---|---|---|---|
| **Base** | `pandoc` | Reports as Word and other files | `lnxdev-report install` |
| **ESP32** | `idf.py` | Build, flash, and debug an ESP32, also the virtual one | `bash scripts/setup_esp_idf.sh` |
| **Test tools** | `usbmon` | USB transfers; the kernel must have it | `sudo modprobe usbmon` |
| **FPGA tools** | `cocotb` | Python part of the same simulation | It comes with the server: Setup: Install on Server, or on WSL |
| **PCB tools** | `fasthenry` | Resistance and inductance of a track | `bash scripts/setup_pcb_tools.sh copper` |
|  | `fastcap` | Capacitance between tracks | `bash scripts/setup_pcb_tools.sh copper` |
|  | `pcb-python` | Impedance of a track from the layers of the board | `bash scripts/setup_pcb_tools.sh copper` |
|  | `gnuradio-python` | Frequencies of a signal, with GNU Radio (2.3 GB) | `bash scripts/setup_pcb_tools.sh gnuradio` |
|  | `openems-python` | Fields of fast signals, with openEMS (2.6 GB) | `bash scripts/setup_pcb_tools.sh openems` |
|  | `Xyce` | Simulate a very large circuit | `bash scripts/setup_pcb_tools.sh xyce` |
| **Local LLM** | `ollama` | Easy work of the agents | See the page Local LLM of the documentation |

<!-- /tools:own -->

!!! danger "Not in WSL"
    `usbmon` needs a computer with only Linux. In WSL, `sudo modprobe usbmon` fails.

See [ESP32](tools/esp32.md) and [Local LLM](tools/local-llm.md). ESP-IDF also contains its own OpenOCD and the virtual ESP32.

## Permissions

<br/>

!!! warning "Permissions are never set automatically"
    Some of them let every user of the server see all network packets or USB transfers. So the checklist only shows the command.

<!-- tools:permission -->

| Group | Program | What you need it for | Command |
|---|---|---|---|
| **Real board** | `serial ports` | Read and write the UART | `sudo usermod -aG dialout "$USER"` |
| **Test tools** | `tcpdump` | Network packets | `sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"` |
|  | `usbmon` | USB transfers; the kernel must have it | `sudo setfacl -m "u:$USER:r" /dev/usbmon*` |
| **Profilers** | `perf` | Functions that need the CPU | `sudo sysctl kernel.perf_event_paranoid=2` |

<!-- /tools:permission -->

## On Your PC

<br/>

The checklist looks only at the server. These programs belong to the PC in front of you:

| Program | What you need it for | How |
|---|---|---|
| **VS Code** with Remote-SSH or WSL | The tasks | [Install and Connect](mcp-server.md) |
| `usbipd` | Only with WSL: gives a USB device to the server | [Download](https://github.com/dorssel/usbipd-win/releases), then its [commands](why-linux.md#commands-that-only-wsl-needs) |
| GTKWave | Look at the waveforms of a simulation | `sudo apt install gtkwave`, or [Download](https://gtkwave.sourceforge.net/) |

!!! success "Next"
    [Check the workspace](workspace.md), then run a test of the [Test Tools](test-framework/test-tools.md).

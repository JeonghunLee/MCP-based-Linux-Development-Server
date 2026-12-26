# Test Tools

<br/>

!!! abstract "Test Tools"
    Programs that find the cause of a problem: **Linux Tools** for software and communication, **FPGA Tools** for programmable logic, **PCB Tools** for the circuit board.
    To **measure the performance**, use the [Profiler](profiler.md).

| Group | Question | Tools | State |
|---|---|---|---|
| **[Linux Tools](#linux-tools)** | Why does a test fail? | GDB, OpenOCD, strace, memcheck, tcpdump, and others | **Works** |
| **[FPGA Tools](#fpga-tools)** | Is the logic of an FPGA right? | cocotb, Icarus Verilog, GTKWave | **Works** |
| **[PCB Tools](#pcb-tools)** | Is the circuit board designed and made correctly? | KiCad, ngspice, Gerbv, thermal camera, and others | All **work** on files, only Xyce is not finished; the thermal camera with `mock` |

## Linux Tools

<br/>

!!! danger "Some of them do not work everywhere"
    Why this server uses Linux, and what is not possible in WSL: [Why Linux](../why-linux.md).

They show **why** a test fails: debuggers, tracers, memory checkers, packet recorders, and viewers of waveforms.

```mermaid
flowchart LR
    FAIL["A TEST FAILS"] --> D["Debug <br/> GDB, OpenOCD"]
    FAIL --> T["Trace <br/> strace, ltrace"]
    FAIL --> M["Memory and threads <br/> memcheck, helgrind"]
    FAIL --> C["Communication <br/> pyserial, tcpdump, usbmon"]
    D & T & M & C --> OUT["Cause in the report"]

    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class FAIL focus
    class D,T,M,C mcp
    class OUT result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Debugger** | Stops a program and shows where it is and what its variables contain. GDB is one |
    | **Backtrace** | The list of functions that called each other, up to the place where the program stopped |
    | **Tracer** | Writes down each call that a program makes, without stopping it. `strace` and `ltrace` are tracers |
    | **System call** | A request of a program to the kernel, for example to open a file or to wait |
    | **Memory leak** | Memory that a program asked for and never gave back |
    | **Register** | A small memory inside the processor or a chip, which controls it or shows its state |
    | **Packet** | One piece of data that is sent over a network or USB |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **A test only tells that something is wrong** | "No answer from the board" can be the cable, the firmware, or the program on the server |
    | **Some mistakes do not fail a test** | A write behind the end of an array can work for months, and then crash |
    | **A rare failure is hard to repeat** | If the tool already runs during the test, the cause is recorded when it happens |
### Overview

<br/>

| Question | Tool | Looks at |
|---|---|---|
| **Where did it crash?** | [GDB](#gdb) | Program of the server, or firmware |
| **What is in a register of the board?** | [OpenOCD](#openocd) | Target board |
| **What does the board print?** | [pyserial](#pyserial) | Target board |
| **What does it ask the kernel for, and where does it wait?** | [strace](#strace) | Program of the server |
| **Which library functions does it call?** | [ltrace](#ltrace) | Program of the server |
| **Is memory used wrongly?** | [memcheck](#memcheck) | Program of the server |
| **Do threads disturb each other?** | [helgrind](#helgrind) | Program of the server |
| **Which packets are sent?** | [tcpdump](#tcpdump) | Network |
| **Which USB transfers?** | [usbmon](#usbmon) | USB |
| What is in the packets? | [Wireshark](#wireshark) | File of tcpdump or usbmon |
| **What does the signal look like?** | [GTKWave](#gtkwave) | File of a test |
| What happens inside the kernel? | `ftrace` | **Planned** |

`step` is a line in the script of a [pipeline](../tools/pipeline.md#steps). Names with `_`, such as `run_gdb`, are MCP tools for an AI agent. The most important lines are in the report, and the whole output is in `run-001/profiling/`.

### Debug

Stop a program or a processor, and look inside.

#### GDB

<br/>

A debugger. It stops a program and shows where it is and what its variables contain.

| About | Details |
|---|---|
| **Program of the server** | `step crash --with gdb ./app` shows the functions that were running when it crashed |
| **Firmware** | `run_gdb`, or `step check --gdb "..."`, see [GDB](../tools/serial-and-gdb.md#gdb) |
| After a failed pipeline | `get_crash_dump` shows the fault, its cause, and the instruction, see [Crash Analysis](../tools/crash-analysis.md) |
| Without hardware | [QEMU](../tools/virtual-board.md), a virtual board |
| Checked with | `CT-TOOL-005`: a crash made on purpose is found |

!!! danger "Debugging changes the board"
    GDB can stop the firmware and write to its memory. On real hardware, an agent must ask for approval first, and lock the board.

!!! info "Blog, in Korean: GDB"
    | Post | Topic |
    |---|---|
    | [ESP32 OpenOCD 와 GDB 사용](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html) | GDB with an ESP32 |
    | [VS Code 설정 및 Debug](https://ahyuo79.blogspot.com/2020/06/vs-code-debug.html) | Debug a C program in VS Code |
    | [GNU binutils 관련 정리](https://ahyuo79.blogspot.com/2014/12/readelf-s.html) | GNU binutils |

    All posts: [Debug-GDB](https://ahyuo79.blogspot.com/search/label/Debug-GDB)

#### OpenOCD

<br/>

Connects a debug probe with JTAG or SWD to the board.

| About | Details |
|---|---|
| **Shows** | Registers of the processor and of the chip |
| **Also does** | Flash and reset |
| How | `read_register`, `flash_firmware`, `reset_target`, see [OpenOCD](../tools/serial-and-gdb.md#openocd) |
| Checked with | `CT-JTAG-*` |

!!! info "Blog, in Korean: OpenOCD"
    | Post | Topic |
    |---|---|
    | [FTDI기반의 OpenOCD 설정 (FT2232)](https://ahyuo79.blogspot.com/2020/02/openocd-ftdi-jtag.html) | OpenOCD with an FT2232 |
    | [ESP32 OpenOCD 와 GDB 사용](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html) | OpenOCD with an ESP32 |

    All posts: [OpenOCD](https://ahyuo79.blogspot.com/search/label/OpenOCD)

### Trace

Write down what a program calls, while it runs.

#### strace

<br/>

Writes down each request of a program to the kernel, such as opening a file or waiting.

| About | Details |
|---|---|
| **How** | `step calls --with strace ./app` |
| **Report shows** | Number of the system calls and the time in them, also while waiting |
| Use it when | A program hangs, or is slow without using the processor |
| Checked with | `CT-TOOL-001` |

!!! info "Blog, in Korean: strace"
    | Post | Topic |
    |---|---|
    | [strace](https://ahyuo79.blogspot.com/2019/04/strace.html) | Options of `strace`, with examples |

    All posts: [Debug-Trace](https://ahyuo79.blogspot.com/search/label/Debug-Trace)

#### ltrace

<br/>

Writes down the calls of library functions, such as `malloc` or `write`.

| About | Details |
|---|---|
| **How** | `step library --with ltrace ./app` |
| **Report shows** | Calls and time of each function |
| Use it when | You want to know how often a program uses a library |
| Checked with | `CT-TOOL-006` |

!!! info "Blog, in Korean: ltrace"
    | Post | Topic |
    |---|---|
    | [ltrace](https://ahyuo79.blogspot.com/2018/12/ltrace.html) | Calls of shared libraries with `ltrace` |

    All posts: [Debug-Trace](https://ahyuo79.blogspot.com/search/label/Debug-Trace)

### Memory and Threads

Find mistakes that often stay unnoticed for a long time.

#### memcheck

<br/>

Checks each access to memory while the program runs. It is a part of `valgrind`.

| About | Details |
|---|---|
| **How** | `step memory --with memcheck ./app` |
| **Report shows** | Invalid accesses, uninitialized values, and leaks |
| **The step fails for** | **Each memory error**, even if the program ends without a message |
| Checked with | `CT-TOOL-003`: a leak made on purpose is found |

!!! example "Screen: memcheck finds two mistakes"
    The program writes five numbers into memory for four, and never frees it. It ends without an error message, but `memcheck` finds both. The colors were added for this page.

    ![Output of memcheck: an invalid write in line 8 of app.c, and 16 lost bytes that were requested in line 5](../imgs/test_tools_memcheck.png)

    | On the screen | Meaning |
    |---|---|
    | **`Invalid write of size 4`** | The program wrote 4 bytes where it must not |
    | **`app.c:8`** | The line that did it: look here first |
    | `0 bytes after a block of size 16` | Directly behind the memory, so it is one number too many |
    | **`definitely lost`** | A leak: nobody can free these 16 bytes any more |
    | `app.c:5` | The line that asked for the memory |

    Lines with `malloc` belong to the C library, not to your mistake. The numbers of the lines need a program that was built with `-g`.

!!! note "Slow"
    `memcheck` and `helgrind` make a program many times slower, so set `--timeout`, and do not use them for tests of time. They work only for programs of the server. For a tool on a Linux board, use `step packets --ssh "..."`.

!!! info "Blog, in Korean: Memory leaks"
    | Post | Topic |
    |---|---|
    | [메모리 누수 탐지](https://ahyuo79.blogspot.com/2014/03/debug.html) | Ways to find a memory leak |

    All posts: [Debug-Memory](https://ahyuo79.blogspot.com/search/label/Debug-Memory)

#### helgrind

<br/>

Finds data that threads share without a lock. It is also a part of `valgrind`.

| About | Details |
|---|---|
| **How** | `step threads --with helgrind ./app` |
| **The step fails for** | **Each thread error**, also if it went well this time |
| Use it when | A program fails only sometimes |
| Checked with | `CT-TOOL-004`: a race made on purpose is found |

### Communication

Record what goes over a serial port, the network, or USB.

#### pyserial

<br/>

Reads and writes the UART, where most boards print their messages.

| About | Details |
|---|---|
| **How** | `read_uart_log`, or `step boot --expect "ready"`, see [Serial Port](../tools/serial-and-gdb.md#serial-port) |
| Checked with | `CT-UART-*` |

#### tcpdump

<br/>

Records the packets of the network while a step or a test runs.

| About | Details |
|---|---|
| **How** | `step network --with tcpdump ./app` |
| **Report shows** | Packets of each connection |
| File | `run-001/profiling/network.pcap` |
| On a Linux board | `tcpdump -i eth0 -c 1000 -w /tmp/board.pcap`, then copy the file. It shows what the board really received |
| Checked with | `CT-NETWORK-002`, not tried with a real board yet |

!!! danger "Packets can contain secrets"
    `tcpdump` and `usbmon` record everything on the server while the step runs, also the data of others. The `.pcap` file stays in the result folder and is never published.

!!! warning "Limits"
    The packets are recorded on the computer, not on the wire, so electrical problems are not visible. Use an [oscilloscope or logic analyzer](test-equipment.md) for these.

!!! info "Blog, in Korean: Network"
    | Post | Topic |
    |---|---|
    | [TCPDUMP 사용법](https://ahyuo79.blogspot.com/2015/09/tcpdump.html) | Options of `tcpdump` |
    | [Android 의 TCPDUMP 설치 및 Linux Tool 설치(bash)](https://ahyuo79.blogspot.com/2015/03/httpsearchme.html) | `tcpdump` on Android |
    | [netstat 의 기본이용법 및 network 문제파악](https://ahyuo79.blogspot.com/2019/03/netstat.html) | `netstat`, and finding network problems |

    All posts: [Debug-Network](https://ahyuo79.blogspot.com/search/label/Debug-Network) · [NET-Packet Sniffer](https://ahyuo79.blogspot.com/search/label/NET-Packet%20Sniffer)

#### usbmon

<br/>

!!! danger "Not possible in WSL"
    The kernel of WSL is built without `usbmon`. Use a computer with only Linux.

Records the USB transfers. It belongs to the Linux kernel.

| About | Details |
|---|---|
| **How** | `step usb --with usbmon ./app` |
| **Report shows** | Transfers of each USB device |
| State | Not tried with a real device yet. **Not possible in WSL** |

!!! info "Blog, in Korean: USB in Linux"
    | Post | Topic |
    |---|---|
    | [Linux USB Host URB 분석](https://ahyuo79.blogspot.com/2014/11/usb-host-gadget-debug-2.html) | USB transfers (URB) of a Linux host |
    | [Linux USB Descriptor 분석방법-1](https://ahyuo79.blogspot.com/2017/10/linux-usb-1.html) | USB descriptors in Linux 1 |
    | [Linux USB Descriptor 분석방법-2](https://ahyuo79.blogspot.com/2014/11/usb-debug.html) | USB descriptors in Linux 2 |
    | [USB Device Descriptor 기본구조](https://ahyuo79.blogspot.com/2014/10/usb-device-descriptor.html) | How a descriptor is built |
    | [USB OTG (Gadget) 이해 및 설정](https://ahyuo79.blogspot.com/2020/11/usb-device-gadget-cdc.html) | Linux as a USB device: gadget |
    | [USB OTG (Gadget Config FS) 사용법](https://ahyuo79.blogspot.com/2020/11/usb-otg-gadget-config-fs.html) | Gadget with ConfigFS |

    All posts: [IF-USB](https://ahyuo79.blogspot.com/search/label/IF-USB) · [Debug-USB](https://ahyuo79.blogspot.com/search/label/Debug-USB) · [IF-USB-DEVICE](https://ahyuo79.blogspot.com/search/label/IF-USB-DEVICE)

#### Wireshark

<br/>

Shows what is in each recorded packet. `tshark` is the same for the terminal.

| About | Details |
|---|---|
| **How** | Copy the `.pcap` file to your PC, and open it |
| In a test | **Planned** for later, as `FIXTURE-006` |

With `tshark`, after `sudo apt install tshark`:

| Question | Command |
|---|---|
| **How many packets and bytes?** | `tshark -r network.pcap -q -z io,stat,0` |
| **Were packets sent again?** | `tshark -r network.pcap -Y tcp.analysis.retransmission` |
| How long does an answer take? | `tshark -r network.pcap -Y tcp.analysis.ack_rtt -T fields -e tcp.analysis.ack_rtt` |
| Are packets broken? | `tshark -r network.pcap -Y _ws.malformed` |
| Who talks to whom, and how fast? | `tshark -r network.pcap -q -z conv,tcp` |
| Which protocols are used? | `tshark -r network.pcap -q -z io,phs` |
| **Which USB transfers failed?** | `tshark -r usb.pcap -Y "usb.urb_status != 0"` |
| How much data for each USB endpoint? | `tshark -r usb.pcap -T fields -e usb.endpoint_address -e usb.data_len` |

!!! info "Blog, in Korean: Wireshark"
    | Post | Topic |
    |---|---|
    | [Wireshark를 이용하여 Window에서 USB 분석](https://ahyuo79.blogspot.com/2016/04/wireshark-usb.html) | USB with Wireshark on Windows |
    | [Wireshark로 RTSP 와 H.264 분석](https://ahyuo79.blogspot.com/2016/12/wireshark-rtsp-h264.html) | RTSP and H.264 with Wireshark |

    All posts: [Tool-Wireshark](https://ahyuo79.blogspot.com/search/label/Tool-Wireshark)

### In a Fixture

<br/>

A fixture starts and stops `strace`, `vmstat`, or `tcpdump` around a test, so that the test itself can check what they have recorded: `CT-TOOL-001`, `CT-TOOL-002`, and `CT-NETWORK-002`. See [Fixtures](fixtures.md#test-tools-and-profiler-in-a-fixture).

### Setup

<br/>

`lnxdev-config --check` shows what is missing, and `lnxdev-config --check --install` installs it, see [Install Tools](../install-tools.md). By hand:

```bash
sudo apt install gdb gdb-multiarch openocd valgrind strace ltrace tcpdump iverilog ngspice gerbv
```

Install `gtkwave` on the computer with a screen where you look at the waveforms:

```bash
sudo apt install gtkwave
```

`tcpdump` needs a permission to capture. This lets every user of the server capture all of its packets, so do it only on a development server:

```bash
sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"
```

`usbmon` also needs the kernel module, and access to its devices. **WSL does not have it**, because its kernel is built without this module:

```bash
sudo modprobe usbmon
sudo setfacl -m "u:$USER:r" /dev/usbmon*       # until the next restart
```

!!! danger "Not possible in WSL"
    The kernel of WSL has no `usbmon`, so this command fails there. See [Limits of WSL](../why-linux.md#limits-of-wsl).

A tool that is missing or has no permission makes the step fail, and the log shows the reason.

!!! success "Next"
    Measure the performance with the [Profiler](profiler.md).

## FPGA Tools

<br/>

They simulate the logic of an FPGA, and show every signal inside it.

### cocotb and Icarus Verilog

<br/>

Icarus Verilog simulates the logic of an FPGA. cocotb controls it from Python and plays the chips around it.

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **FPGA**, **CPLD** | Chips whose logic you program yourself |
    | **RTL** | The source of this logic, in Verilog or VHDL |
    | **Simulation** | The computer calculates what each signal does. No board is needed |
    | **FIFO** | A queue: what goes in first comes out first |
    | **PWM** | A signal that is high for a part of each period, for example to dim a light |

!!! question "Why is this important"
    A simulation shows **every** signal inside the logic. On a real FPGA you see only its pins. So a mistake is found before the image for the FPGA is built, which can take long.

```mermaid
flowchart LR
    RTL["Logic <br/> fpga/pwm.v"] --> SIM["SIMULATION <br/> Icarus Verilog"]
    CO["cocotb <br/> fpga/bench_pwm.py"] -->|clock, reset, data| SIM
    SIM --> VCD["Waveform <br/> .vcd"]
    VCD --> PY["Test checks <br/> edges and times"]
    PY --> RES["Passed or failed"]
    VCD -.->|you look at it| GTK["GTKWave"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class RTL,CO entry
    class SIM focus
    class VCD,PY mcp
    class RES,GTK result
```

```bash
sudo apt install iverilog
lnxdev-board-test run "CT-FPGA-*"
```

!!! example "Screen: a simulated PWM"
    The picture of `CT-FPGA-002`.

    ![Signal out with five periods each of 25, 50, and 80 percent](../imgs/fpga_pwm.svg)

    | On the screen | Meaning |
    |---|---|
    | **`rst_n`** low | The reset at the beginning. `out` must stay low meanwhile |
    | **`out`** | Always 2 µs from one rising edge to the next, but high for 25%, 50%, and then 80% of it |

    If the periods differ, look at the counter in `pwm.v`.

To test your own logic, put `<name>.v` and `bench_<name>.py` into `mcp/pytest/test_tools/fpga/`, and call `fixture_022.fpga.run("<name>")` in a test. The tests of the FIFO are explained at [FPGA](test-equipment.md#fifo-of-the-ft2232h).

### GTKWave

<br/>

Shows the signals of a **simulation**, so that you can zoom and measure times. This is its main use. Because it reads `.vcd` files, it also opens the recordings of an oscilloscope or a logic analyzer.

Tests with an oscilloscope, a logic analyzer, or a simulation save two files for each waveform in `run-001/test/`:

| File | Shows | Open it with |
|---|---|---|
| `CT-DIGILENT-004-1.svg` | The important part, also in the published result | A browser |
| **`CT-DIGILENT-004-1.vcd`** | All samples, to zoom and to measure times | **GTKWave** |

```bash
sudo apt install gtkwave
gtkwave ~/workspace/result/<job_id>/run-001/test/CT-DIGILENT-004-1.vcd
```

Double-click a signal to show it. For voltages, select `Data Format`, then `Analog` and `Step` in its context menu.

!!! example "Screen: a waveform"
    The picture of `CT-DIGILENT-004` with `mock`: the signal is **simulated**, but a real device gives the same kind of picture.

    ![Square wave of 10 kHz on DIO 0, with equally long high and low parts](../imgs/digilent_pattern.svg)

    | On the screen | Meaning |
    |---|---|
    | **Name** at the signal | The pin that was measured |
    | **High and low parts** | Equally long, so the duty is 50% |
    | **Time axis** | One period takes 0.1 ms at 10 kHz |

    If the periods are different, look at the clock of the sender. If the line stays high or low, look at the wire first.

!!! note "Python decides, GTKWave only shows"
    GTKWave needs a screen and cannot tell whether a signal is right. So a test never waits for it. For MATLAB, `capture_waveform` also saves a `.mat` file.

### FPGA Tests

<!-- tests:FPGA -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-FPGA-001` | Program the FPGA and check the JTAG data path | `FIXTURE-004` | **Yes** | Not yet |
| `CT-FPGA-002` | Simulate a PWM in an FPGA, and check its period and three duties in the waveform | `FIXTURE-022` | **Yes** | Not yet |
| `CT-FPGA-003` | FIFO of an FT2232H and a simulated FPGA: 4096 random bytes come back, also with pauses | `FIXTURE-022` | **Yes** | Not yet |
| `CT-FPGA-004` | FIFO of an FT2232H and a simulated FPGA: a counter arrives without lost bytes, also with pauses | `FIXTURE-022` | **Yes** | Not yet |
| `CT-FPGA-005` | FIFO of an FT2232H and a simulated FPGA: all 256 inputs of a multiplier give the right result | `FIXTURE-022` | **Yes** | Not yet |
| `CT-FPGA-006` | FIFO of an FT2232H and a simulated FPGA: signals inside the FPGA are recorded and sent | `FIXTURE-022` | **Yes** | Not yet |

<!-- /tests:FPGA -->

Without Icarus Verilog, the tests from `CT-FPGA-002` on are skipped.

## PCB Tools

<br/>

!!! note "What works"
    [KiCad](#kicad), [ngspice](#ngspice), [FastHenry and FastCap](#fasthenry-and-fastcap), [openEMS](#openems), [GNU Radio](#gnu-radio), and [Gerbv](#gerbv) have tests, and the [thermal camera](#thermal-camera) has some with an imitated camera. For [Xyce](#xyce) there is a test, but it has not run yet.
    Everything here works on **files**. No finished board was measured, because this needs instruments that are not here.

Tools that check a circuit board **before** it is made, and compare the finished board with its design.

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **PCB** | The printed circuit board: copper, holes, and parts |
    | **Layout** | Where the parts and the copper are on the board |
    | **ERC** | Electrical Rule Check: finds mistakes in the circuit diagram, such as an input that is not connected |
    | **DRC** | Design Rule Check: finds mistakes in the layout, such as two tracks that are too close |
    | **Gerber** | The files that the factory gets, one for each layer |
    | **SPICE** | The usual way to describe and calculate an analog circuit |
    | **Parasitics** | Resistance, inductance, and capacitance that nobody has drawn, but every track has |
    | **Impedance** | How much a track resists a fast signal, in ohm. 50 ohm is usual. Where it changes, a part of the signal comes back |
    | **FR4** | The usual material of a board. Signals are slower on it than in air |
    | **Signal integrity** | Whether a fast signal still has the right shape at the end of its track |

!!! question "Why is this important"
    A mistake in software is corrected in minutes. A mistake in a PCB needs a new board, which takes weeks. These tools find it while it is still a file.

```mermaid
flowchart LR
    DES["Design <br/> KiCad, EasyEDA"] --> CHECK["RULES <br/> ERC, DRC, same design"]
    DES --> SIM["Simulation <br/> ngspice, Xyce"]
    DES --> FIELD["Copper <br/> openEMS, FastHenry, FastCap"]
    CHECK & SIM & FIELD --> GER["Files for the factory <br/> Gerbv"]
    GER --> BOARD["Finished board"]
    BOARD --> MEAS["Measure <br/> Digilent, thermal camera"]
    MEAS --> CMP["Compare with Python"]
    SIM --> CMP
    FIELD -->|real tracks| SIM
    SIM -->|wrong: change a value| DES

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class DES,BOARD entry
    class CHECK focus
    class SIM,FIELD,GER,MEAS mcp
    class CMP result
```

| State | Tool | Question | Ubuntu 24.04 |
|---|---|---|---|
| **Works** | [KiCad](#kicad) | Does the design keep the rules? | That of Ubuntu is version 7, and the tests need **8 or later**: use the repository of KiCad |
| **Works** | [ngspice](#ngspice) | Does the analog circuit do what it should? | Package `ngspice` |
| **Works** | [Gerbv](#gerbv) | Do the files for the factory show the right board? | Package `gerbv` |
| **Works** | [FastHenry and FastCap](#fasthenry-and-fastcap) | How much do the tracks themselves disturb? | No package: `scripts/setup_pcb_tools.sh copper` |
| **Works** | [openEMS](#openems) | Does a fast signal arrive in the right shape? | No package: `scripts/setup_pcb_tools.sh openems` |
| **Works**, without a receiver | [GNU Radio](#gnu-radio) | Which frequencies does a signal contain? | `scripts/setup_pcb_tools.sh gnuradio`, without `sudo` |
| Test written, not run yet | [Xyce](#xyce) | The same as ngspice, for very large circuits | No package: `scripts/setup_pcb_tools.sh xyce` |
| Only `mock` | [Thermal Camera](#thermal-camera) | Does a part of the finished board get too hot? | `lnxdev-thermal` belongs to this server; a real camera is missing |

[Python](#python-for-pcb-data) connects them and is already there.

```bash
sudo add-apt-repository ppa:kicad/kicad-10.0-releases
sudo apt install --no-install-recommends kicad ngspice gerbv
bash scripts/setup_pcb_tools.sh                     # FastHenry, FastCap, and the symbols of KiCad; one minute
bash scripts/setup_pcb_tools.sh boards              # the reference board of TI, 180 MB
bash scripts/setup_pcb_tools.sh gnuradio openems    # large: 2.3 GB and 2.6 GB
lnxdev-board-test run "CT-PCB-*"
```

!!! info "Nothing changes in the system"
    `scripts/setup_pcb_tools.sh` needs no `sudo`. It puts everything into `mcp/tools`, and you remove a program by deleting its folder there.
    These programs are not part of this project and keep their own licenses: openEMS, GNU Radio, and Xyce have the GPL-3.0, FastHenry and FastCap that of the MIT.

### PCB Tests

<!-- tests:PCB -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-PCB-001` | Simulate a low-pass filter with ngspice, and check its cutoff frequency with two capacitors | `FIXTURE-024` | **Yes** | Not yet |
| `CT-PCB-002` | Simulate the start of a 3.3 V supply with ngspice: time, overshoot, and final voltage | `FIXTURE-024` | **Yes** | Not yet |
| `CT-PCB-003` | Read the files for the factory with Gerbv: every layer, the size of the board, and copper near the edge | `FIXTURE-024` | **Yes** | Not yet |
| `CT-PCB-004` | Compare the holes with the copper on both sides, and find a drill file that is moved by 0.5 mm | `FIXTURE-024` | **Yes** | Not yet |
| `CT-PCB-005` | ERC with KiCad: the circuit diagram has no mistake, and a pin without a connection is found | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-006` | DRC with KiCad: the layout has no mistake; two tracks that are too close and a missing track are found | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-007` | Make the files for the factory with KiCad, and check them with Gerbv: all layers, size, and holes | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-008` | Simulate the circuit diagram of KiCad itself with ngspice, and check its cutoff frequency | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-009` | Change a resistor in the circuit diagram of KiCad, and simulate it again with ngspice after each change | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-010` | Compare the layout with the circuit diagram: a changed value, a forgotten part, and a wrong connection are found; list the parts to buy | `FIXTURE-025` | **Yes** | Not yet |
| `CT-PCB-011` | Calculate the impedance of tracks from their inductance with FastHenry and their capacitance with FastCap | `FIXTURE-035` | **Yes** | Not yet |
| `CT-PCB-012` | Give the calculated track to ngspice: a fast edge overshoots, and a resistor that fits the track stops it | `FIXTURE-035` | **Yes** | Not yet |
| `CT-PCB-013` | Simulate a clock with ngspice, and show with GNU Radio which frequencies it sends out with fast and slow edges | `FIXTURE-036` | **Yes** | Not yet |
| `CT-PCB-014` | Calculate a line of 600 parts with ngspice and with Xyce: both must give the same delay | `FIXTURE-037` | **Yes** | Not yet |
| `CT-PCB-015` | Calculate the impedance of a track with openEMS from 1 to 5 GHz, in air and on FR4, and compare it with FastHenry and FastCap | `FIXTURE-038` | **Yes** | Not yet |
| `CT-PCB-016` | Check our impedance calculation with the reference board of TI for the AM62A7: USB, HDMI, camera, and LPDDR4 tracks | `FIXTURE-039` | **Yes** | Not yet |
| `CT-PCB-017` | Check the import of KiCad with the reference board of TI for the AM62A7: every connection is the same as in the list of TI | `FIXTURE-039` | **Yes** | Not yet |

<!-- /tests:PCB -->

A test is skipped if one of its programs is missing. All of them work on files, so there is no `hil`.

### Design

Draw the board, and check its rules.

#### KiCad

Draws the circuit diagram and the layout. Its program `kicad-cli` works without a window, so a pipeline can check every change of the design:

```bash
kicad-cli sch erc --exit-code-violations --format json -o erc.json board.kicad_sch
kicad-cli pcb drc --exit-code-violations --format json -o drc.json board.kicad_pcb
```

With `--exit-code-violations`, a broken rule fails the step.

!!! example "Screen: the circuit diagram that is checked"
    The picture of `CT-PCB-005`: the example in `mcp/pytest/test_tools/pcb/filter/`.

    ![A connector with three pins, a resistor of 1 kOhm, and a capacitor of 100 nF](../imgs/pcb_kicad_circuit.svg)

    | On the screen | Meaning |
    |---|---|
    | **Green lines** | Connections. Every pin must end at one |
    | **`OUT`**, twice | Lines with the same name are connected, also without a line between them |
    | **`J1`**, **`R1`**, **`C1`** | The parts, with the same names on the finished board |

| Test | What happens |
|---|---|
| `CT-PCB-005` | **ERC**. Then a line is removed on purpose, and must be found |
| `CT-PCB-006` | **DRC**. Then two tracks are too close and one is missing, and both must be found |
| `CT-PCB-007` | Makes the files for the factory and one `.zip`, and checks them with [Gerbv](#gerbv) |
| `CT-PCB-008` | Gives the circuit diagram itself to [ngspice](#ngspice). So a wrong value in the drawing is found, and nobody types the circuit again |
| `CT-PCB-009` | [Changes a value](#change-and-simulate-again) in the diagram and simulates again, three times |
| `CT-PCB-010` | **Compares** the layout with the diagram, and lists the parts to buy. Then a value, a part, and a connection are wrong, and all three must be found |

To check your own design, copy its folder to `mcp/pytest/test_tools/pcb/<name>/`, and use `fixture_025.kicad.project("<name>")` in a test.

!!! warning "Only errors fail a test"
    KiCad also gives warnings, for example that a library is not known on this server. The tests leave them out.

#### EasyEDA

EasyEDA is a program in the browser for circuit diagrams and layouts. You can draw there, but it has **no command line**, so a pipeline cannot check its files. Take the design into KiCad once; from then on, everything of this page works with it.

1. In EasyEDA, save the project as a file (backup).
2. In the window of KiCad: **File → Import Non-KiCad Project → EasyEDA**.
3. Look at the result, run ERC and DRC, and save it. Copy the folder to `mcp/pytest/test_tools/pcb/<name>/`.

!!! danger "Do not import without a window"
    `kicad-cli` cannot read EasyEDA. The Python module of KiCad 10 can, but it was tried with a public example and is not reliable: the program crashed, and the check then showed hundreds of mistakes. So look at an imported design yourself before you order it. The way through the window has not been tried on this server yet.

If you only need the check of the files for the factory, export **Gerber** from EasyEDA and look at them with [Gerbv](#gerbv).

#### Reference Board of TI

The small examples show how a tool works. Whether its result is **right for a real board** shows a board that already works: **SK-AM62A-LP**, the starter kit of TI for the **AM62A7**, with 12 layers and LPDDR4. TI publishes its layout, its layers, and the impedance of its tracks. The board itself is not checked, because it is known to be good: it checks **our tools**.

!!! example "Screen: our calculation and the values of TI"
    The picture of `CT-PCB-016`.

    ![Calculated points beside the line of the values that TI has ordered, from 40 to 100 ohm](../imgs/pcb_reference_impedance.svg)

    | On the screen | Meaning |
    |---|---|
    | **Straight line** | What TI has ordered from its factory: 40 ohm for LPDDR4 data, 90 ohm for USB, 100 ohm for HDMI and cameras |
    | **Other line** | What our calculation says for the same width, distance, and layers. The largest difference is 3.6 % |

    A track is not exactly a rectangle but a little narrower at its upper side. This is why the calculation is mostly 2 to 3 % too low.

| Test | What it shows |
|---|---|
| `CT-PCB-016` | The impedance is calculated correctly: 9 kinds of tracks, all within the tolerance of the factory |
| `CT-PCB-017` | KiCad reads the layout of another program (Allegro) without a mistake: all 5576 pins are connected as in the list of TI |

So you can start with a board that works, and change it for your own project. These designs were opened with `kicad-cli pcb import` or with KiCad on this server:

| Processor of TI | Board | Where the design comes from | Format | License |
|---|---|---|---|---|
| **AM62A7** | SK-AM62A-LP | [Page of the board](https://www.ti.com/tool/SK-AM62A-LP), [design files SPRR491](https://www.ti.com/lit/zip/SPRR491) | Allegro | Terms of TI |
| **TDA4VM** | BeagleBone AI-64 | [beagleboard/beaglebone-ai-64](https://github.com/beagleboard/beaglebone-ai-64) | Allegro | CC-BY-4.0 |
| **AM625** | BeaglePlay | [beagleboard/beagleplay](https://github.com/beagleboard/beagleplay) | Altium | CC-BY-4.0 |
| **AM6232** | PocketBeagle 2, moved to KiCad | [mwelling/pocketbeagle2-kicad](https://github.com/mwelling/pocketbeagle2-kicad); [original](https://openbeagle.org/pocketbeagle/pocketbeagle-2) | KiCad, also the circuit diagram | Not stated in this repository |

!!! warning "Do not publish the files of TI"
    `scripts/setup_pcb_tools.sh boards` downloads the design of the AM62A7 from TI to your server, with its source in `SOURCE.txt`. The files belong to TI and are not in this repository.

### Circuit Simulation

Calculate the circuit before it is built.

#### Change and Simulate Again

Change a value, look at the result, and change it again: this is how a circuit is developed. It works on Linux in two ways, with the **same file**.

!!! example "Screen: the circuit that you can change"
    The picture of `CT-PCB-009`: the example in `mcp/pytest/test_tools/pcb/simulation/`.

    ![A source V1, a resistor R1 of 1 kOhm, and a capacitor C1 of 100 nF in a circle](../imgs/pcb_simulation_circuit.svg)

    | On the screen | Meaning |
    |---|---|
    | **`V1`** | The source of the signal. A simulation needs one; on the real board it is another device |
    | **`GND`** | The zero point of all voltages. Without it, ngspice calculates nothing |
    | **`IN`**, **`OUT`** | Names of the lines, to find them in the result |

=== "By hand, with a window"

    ```bash
    cp -r ~/workspace/mcp/pytest/test_tools/pcb/simulation ~/my-circuit
    kicad ~/my-circuit/simulation.kicad_pro
    ```

    1. Open the circuit diagram, then **Inspect → Simulator**.
    2. Press **Run**, and choose the line `OUT`.
    3. Double-click `R1` in the diagram, change its value, and press **Run** again.

    WSL shows the window on Windows by itself. On a server without a screen, open the folder with KiCad on your own computer.

=== "Without a window"

    An AI agent or a pipeline does the same with the functions of `fixture_025`:

    ```python
    circuit = fixture_025.kicad.project("simulation") / "simulation.kicad_sch"
    fixture_025.kicad.set_value(circuit, "R1", "2k")
    curve = fixture_025.pcb.sweep(fixture_025.kicad.netlist(circuit))
    ```

!!! example "Screen: three values of the same resistor"
    The second picture of `CT-PCB-009`.

    ![Three curves that are flat on the left and fall on the right, the one of 10 kOhm first](../imgs/pcb_simulation_change.svg)

    With 1 kOhm the line falls at 1592 Hz, with 2 kOhm at 796 Hz, and with 10 kOhm at 159 Hz. If all lines were the same, the change would not have reached the simulation.

#### ngspice

Calculates the voltages and currents of an analog circuit, for example the start of a supply or a filter. The result can be compared with a measurement of [Digilent](test-equipment.md#digilent): if both differ, a part is wrong or the model is.

!!! example "Screen: a low-pass filter"
    The picture of `CT-PCB-001`.

    ![Two curves that are flat on the left and fall on the right; the one of 220 nF falls earlier](../imgs/pcb_low_pass.svg)

    | On the screen | Meaning |
    |---|---|
    | **0 dB**, on the left | Slow signals pass completely |
    | **The line falls** | Fast signals are held back. The cutoff frequency is at -3 dB: 1592 Hz with 100 nF |
    | **Second line** | A larger capacitor, 220 nF, moves it to 723 Hz |

    If the measured board falls at another frequency, look at the values of the resistor and the capacitor.

!!! example "Screen: the start of a supply"
    The picture of `CT-PCB-002`.

    ![The output rises to 3.3 V within one millisecond and stays there](../imgs/pcb_supply_start.svg)

    The voltage must rise without a step back and must not go far above 3.3 V. A supply that starts too fast goes above the limit; the test makes this mistake on purpose, and finds it.

To calculate your own circuit, put `<name>.cir` into `mcp/pytest/test_tools/pcb/`, let it write `result.txt`, and call `fixture_024.pcb.simulate("<name>", c="220n")` in a test. The values replace those behind `.param`.

#### Xyce

Also calculates SPICE circuits, and is made for very large ones. Start with ngspice, and use Xyce only if that takes too long.

`CT-PCB-014` gives a line of 600 parts to both programs, and both must find the same delay. **It is written, but has not run yet**: Xyce has to be built from its source, which takes long.

### Copper and Fields

Calculate what the tracks themselves do.

#### openEMS

Calculates the electromagnetic field around the copper in three dimensions. It answers questions about fast signals such as USB or Ethernet: impedance, reflections, and crosstalk. One straight track takes half a minute, a whole board can take hours.

!!! example "Screen: the impedance of a track"
    The picture of `CT-PCB-015`: a track of 3 mm on a usual board of 1.6 mm.

    ![Two nearly flat lines: about 92 ohm in air and about 52 ohm on FR4](../imgs/pcb_field.svg)

    | On the screen | Meaning |
    |---|---|
    | **Upper line** | The track in air: 92 ohm. The formula says 93 ohm, FastHenry with FastCap 95 ohm |
    | **Lower line** | The same track on FR4: 52 ohm. So 3 mm is a good width for 50 ohm |
    | **Nearly flat** | Good: all frequencies see the same track |

    A line that goes up and down shows reflections, or a calculation with too little space around the track.

!!! note "No cable and no instrument needed"
    It is only a calculation on the server. To **measure** a real board, you would need a 50 ohm cable and a network analyzer (VNA), which most people do not have at home. The Analog Discovery 2 is too slow for this. So the test compares the calculation with a known formula.

#### FastHenry and FastCap

| Tool | Calculates | Useful for |
|---|---|---|
| **FastHenry** | Resistance and inductance of tracks | Voltage drop and noise of a supply |
| **FastCap** | Capacitance between conductors | Slow edges, and signals that disturb each other |

The impedance of a track follows from both together. `CT-PCB-011` compares it with a formula for three widths. It also checks the speed of the signal, which must be that of light: a good proof, because the two programs know nothing of each other.

!!! example "Screen: a fast signal at the end of a track"
    The picture of `CT-PCB-012`: the calculated track is part of the circuit of ngspice.

    ![One line jumps to almost 6 V and swings, the other rises to 3.3 V and stays](../imgs/pcb_fast_edge.svg)

    | On the screen | Meaning |
    |---|---|
    | **Line that swings** | The output has 10 ohm, the track 50 ohm. The signal comes back from the end and adds up to 5.8 V |
    | **Line that stays at 3.3 V** | A resistor that fits the track. This is why fast lines often have a small resistor near the output |

    A chip for 3.3 V can be damaged by 5.8 V. Look at this for every fast line that is longer than a few centimeters.

!!! note "Which program for which track?"
    FastCap is right for a track **on the outside** of a board. For a thin track **between** two layers it was tried with the board of TI and gave wrong values. There, use the calculation of the cross section of `CT-PCB-016`: put the width, the distance, and the layers of your board into `mcp/pytest/test_tools/stackup.py`.

To calculate your own track, call `fixture_035.copper.track(width, height)` in a test, in mm. It is in air; on FR4 the impedance is lower, see [openEMS](#openems).

### Files for the Factory

Look at what the factory really gets.

#### Gerbv

Shows and exports the Gerber files, layer by layer. This is the last look at what the factory really gets.

!!! example "Screen: all layers of a board"
    The picture of `CT-PCB-003`: the example board in `mcp/pytest/test_tools/pcb/example/`.

    ![A board with blue copper on the front, an orange track on the back, and white holes in round pads](../imgs/pcb_layers.svg)

    | On the screen | Meaning |
    |---|---|
    | **Black frame** | The edge of the board, 50 mm x 30 mm |
    | **Blue**, **orange** | Copper on the front and on the back |
    | **White circles** | Holes. Each one must be in the middle of its round pad |

    If all holes are moved in the same direction, the drill file has another origin than the layers.

| Test | Finds |
|---|---|
| `CT-PCB-003` | A layer that is missing or broken, a wrong size, and copper too close to the edge |
| `CT-PCB-004` | Holes that do not fit on the copper. It measures the copper around each hole, exact to 0.05 mm |

!!! danger "Gerbv says that all is well, even for a broken file"
    It ends with 0 if a file is missing or cannot be read. The tests therefore read its messages. Do the same in your own script.

### Order the Board

**Written, but not tried with the real manufacturer yet**: PCBWay has to give you a key first. The way up to the files for the manufacturer works, see `CT-PCB-007`. A PCB can be ordered online, and some manufacturers let a program do a part of it. So the way from the design to the order can be one [pipeline](../tools/pipeline.md):

```mermaid
flowchart LR
    K["KiCad <br/> ERC, DRC"] --> E["Export <br/> Gerber, drill, parts"]
    E --> C["CHECK <br/> CT-PCB tests"]
    C -->|passed| Q["Price <br/> of the manufacturer"]
    Q --> CART["Shopping cart"]
    CART --> YOU["YOU <br/> check and pay"]
    YOU --> ST["State of the production"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class K entry
    class E,C,Q,CART mcp
    class YOU focus
    class ST result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Gerber files** | One drawing for each layer of the board; the manufacturer works from them |
    | **API** | A website for programs instead of people |
    | **Key** | The password of a program. Who has it can order in your name |
    | **HASL**, **Immersion gold** | Surface of the pads: tin, or gold for very small parts |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **Nobody types the size again** | It is read from the same files that are ordered |
    | **The price is known during the design** | A smaller hole or a fourth layer can cost several times as much |
    | **Only checked files are ordered** | The pipeline stops when a test fails |

#### Order with PCBWay

The command `lnxdev-pcb-order` does one step at a time:

```bash
lnxdev-pcb-order look  board.zip
lnxdev-pcb-order price board.zip --quantity 5 --city Seoul --postal-code 04524
lnxdev-pcb-order cart  board.zip --quantity 5 --days 3 --approved
lnxdev-pcb-order state W0002AS1
```

| Step | What it does | What leaves the server |
|---|---|---|
| `look` | Reads size, layers, and the smallest hole from the files | **Nothing** |
| `price` | Asks for the price of each production time, and of the shipping | Size, options, city, and postal code; **not the design** |
| `cart` | Puts the board into the shopping cart | **The design.** Only with `--approved`, after a person has allowed it |
| `state` | Shows which steps of the production are finished | The order number |
| Pay | **Not possible with this command** | You do it on the website |

Give `cart` the same options as `price`, for example `--color` and `--thickness`. `lnxdev-pcb-order price --help` shows all of them. The API does not name the currency of its prices, so check it in the shopping cart.

!!! tip "Get a key"
    1. Register at [PCBWay](https://www.pcbway.com/), then ask for access to the API at the address on [its page](https://www.pcbway.com/api_cooperation.html). PCBWay decides who gets it.
    2. Write the key into a file that only you can read:

    ```bash
    install -m 600 /dev/null ~/.config/lnxdev-mcp/pcbway-key
    nano ~/.config/lnxdev-mcp/pcbway-key
    ```

    Never put the key into a project, an issue, or a chat.

| What was tried | Result |
|---|---|
| Files of KiCad and of the example | **Read correctly** |
| All steps with an imitated manufacturer | **Passed** in the tests of this server |
| The real PCBWay | Not yet, a key is needed |

#### Manufacturers

| Manufacturer | Connection | What a program can do | Access |
|---|---|---|---|
| **PCBWay**, used here | [API for partners](https://api-partner.pcbway.com/) | Price, shopping cart, cancel, payment, and state of the production; each is a call of its own | Ask PCBWay for it |
| JLCPCB, **Planned** | [API](https://api.jlcpcb.com/) | Price, order, and state of the production | Register and apply; free |
| Aisler, **Planned** | [Plugin for KiCad](https://github.com/AislerHQ/PushForKiCad) | Uploads the files; you order on the website | None stated |

!!! danger "A program never pays"
    An order costs money and cannot be taken back once the production has started. The pipeline stops at the shopping cart, and a person checks the price, the files, and the address. The keys of the API stay on the server.

!!! warning "An upload gives your design to another company"
    Check first whether you may do this, for example with a design of your employer.

### Finished Board

Measure the real board, and compare it with the design.

#### Thermal Camera

For the **heat inspection of a PCB**: it shows the temperature of the whole board in one picture, without touching it.

!!! abstract "Terms"
    - **PCB**: the printed circuit board with all its parts.
    - **Hot spot**: a small place that is much warmer than its surroundings.
    - **Thermal image**: a picture in which each pixel is a temperature.

!!! question "Why is this important"
    A part can get too hot while all functions still work. Then every other test passes, and the board fails later. A sensor inside the processor sees only the processor, but the camera also sees the regulators, the connectors, and the PCB itself.

| Question of the inspection | Possible cause | Test |
|---|---|---|
| Is a place much warmer than the board? | Short circuit, bad solder joint, wrong or damaged part | `CT-THERMAL-003` |
| Does a part exceed its limit under load? | Missing heat sink, regulator with too much load | `CT-THERMAL-002` |
| What warms up when the load starts? | Shows which part uses the power | `CT-THERMAL-004` |
| How hot will it get in the end? | Too little cooling, seen after the first minute | `CT-THERMAL-005` |

The camera shows **where** it is hot, not why. Measure the voltage and current there next, for example with [Digilent](test-equipment.md#digilent). To analyze your own images, see [Thermal Images](../tools/sub-mcp.md#thermal-images-of-the-target-board).

##### Thermal Camera Tests

<!-- tests:THERMAL -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-THERMAL-001` | Take a thermal image of the board and check its range | - | **Yes** | Not yet |
| `CT-THERMAL-002` | Check the temperature of each part of the board under load | - | **Yes** | Not yet |
| `CT-THERMAL-003` | Find the places that are much warmer than the board | - | **Yes** | Not yet |
| `CT-THERMAL-004` | Compare the board before and under load, and find what warms up | - | **Yes** | Not yet |
| `CT-THERMAL-005` | Predict the final temperature of the processor from its warm-up | - | **Yes** | Not yet |

<!-- /tests:THERMAL -->

#### GNU Radio

Shows which frequencies a signal contains. A clock of 10 MHz also sends at 30, 50, 70 MHz, and so on, and can disturb a radio there.

!!! example "Screen: the frequencies of a clock"
    The picture of `CT-PCB-013`: ngspice makes the clock, GNU Radio takes it apart.

    ![Two falling lines; the one with slow edges is much lower at high frequencies](../imgs/pcb_clock_spectrum.svg)

    | On the screen | Meaning |
    |---|---|
    | **Upper line** | Edges of 1 ns: much is left at high frequencies |
    | **Lower line** | Edges of 10 ns: 19 dB less at 90 MHz, which is only a ninth |

    If a board disturbs radios, make the edges slower first. Many chips have a setting for it.

!!! note "No receiver here"
    GNU Radio can also receive **real** radio signals of a board. This needs a receiver, called SDR, which this server does not have. So the test uses only a calculated signal.

#### Python for PCB Data

**Planned.** Reads the parts and their positions from KiCad, compares simulation and measurement, and writes the report. For example, it can give the places of the parts to the [thermal camera](#thermal-camera), so that a hot spot gets the name of a part.

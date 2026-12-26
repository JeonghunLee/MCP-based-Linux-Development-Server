# Test Tools

<br/>

!!! abstract "Test Tools"
    Linux tools that show **why** a test fails: debuggers, tracers, memory checkers, packet recorders, and viewers of waveforms.
    To **measure the performance**, use the [Profiler](profiler.md).

```mermaid
flowchart LR
    FAIL["A TEST FAILS"] --> D["Debug <br/> GDB, OpenOCD"]
    FAIL --> T["Trace <br/> strace, ltrace"]
    FAIL --> M["Memory and threads <br/> memcheck, helgrind"]
    FAIL --> C["Communication <br/> pyserial, tcpdump, usbmon"]
    FAIL --> W["Signals <br/> GTKWave, MATLAB"]
    D & T & M & C & W --> OUT["Cause in the report"]

    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class FAIL focus
    class D,T,M,C,W mcp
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

## Why Linux

<br/>

[AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/) runs its tests with real hardware on Windows. This server exists for what is hard or not possible there:

| Weak point of Windows | On this server | State |
|---|---|---|
| Each tool and driver is used in its own way | **One simple way with MCP**: the AI agent asks, the server does it on the board, and the result comes back as text | **Works** |
| **No `valgrind`**: wrong use of memory is found late | `memcheck` and `helgrind` around any step or test | **Works** |
| Many tools only have a window, which a test cannot use | `strace`, `ltrace`, `perf`, and `gdb` write text, which goes into the report | **Works** |
| **The kernel is closed** | `ftrace` shows what happens inside it | **Planned** |
| USB is recorded with USBPcap, an extra driver that can disturb others | `usbmon` belongs to the kernel | Implemented, not tried with a real device yet; not possible in WSL |
| Network packets need an extra driver | `tcpdump` starts and stops with the test | Implemented, not tried with a real board yet |
| Somebody is logged in and works on the same PC | A server without a screen: services, SSH, and locks for each device | **Works** |
| The tools for a Linux board run only on Linux | The same tools on the server and, with SSH, on the board | Implemented, not tried with a real board yet |

!!! warning "WSL has only a part of it"
    WSL is Linux, but Windows still owns the USB devices. They reach WSL over a network connection, which is slower, and there is no `usbmon`. A computer with only Linux does not have these limits, and the same installation works there.

## Which Tool

<br/>

| Question | Tool | On | How |
|---|---|---|---|
| **Where did it crash?** | GDB | Server | `step crash --with gdb ./app` |
| | GDB | Target board | `run_gdb`, or `step check --gdb "..."` |
| | Crash dump | Target board (Cortex-M) | `get_crash_dump` |
| **What is in a register?** | OpenOCD, QEMU | Target board | `read_register` |
| **What does it ask the kernel for, and where does it wait?** | `strace` | Server | `step calls --with strace ./app` |
| **Which library functions does it call?** | `ltrace` | Server | `step library --with ltrace ./app` |
| **What happens inside the kernel?** | `ftrace` | Server | **Planned** |
| **Is memory used wrongly?** | `memcheck` | Server | `step memory --with memcheck ./app` |
| **Do threads disturb each other?** | `helgrind` | Server | `step threads --with helgrind ./app` |
| **What does the board print?** | pyserial | Target board | `read_uart_log`, or `step boot --expect "ready"` |
| **Which packets are sent?** | `tcpdump` | Server | `step network --with tcpdump ./app` |
| **Which USB transfers?** | `usbmon` | Server | `step usb --with usbmon ./app` |
| **What does the signal look like?** | GTKWave, MATLAB | Files of a test | [Look at the Waveforms](test-equipment.md#look-at-the-waveforms) |

Names with `_`, such as `run_gdb`, are MCP tools for an AI agent. `step` is a line in the script of a [pipeline](../tools/pipeline.md#steps).

## Debug the Target Board

<br/>

| Tool | Does | Details |
|---|---|---|
| **GDB** | Breakpoints, backtraces, and variables | [GDB](../tools/serial-and-gdb.md#gdb) |
| **OpenOCD** | Connects a debug probe with JTAG or SWD: flash, reset, and registers | [OpenOCD](../tools/serial-and-gdb.md#openocd) |
| Crash dump | Fault type, cause, and failing instruction. A pipeline does this by itself after a failed test | [Crash Analysis](../tools/crash-analysis.md) |
| pyserial | Reads and writes the UART | [Serial Port](../tools/serial-and-gdb.md#serial-port) |
| QEMU | A virtual board, to debug without hardware | [Virtual Board](../tools/virtual-board.md) |

!!! danger "Debugging changes the board"
    GDB can stop the firmware and write to its memory. On real hardware, an agent must ask for approval first, and lock the board.

## Check a Program of the Server

<br/>

Put `--with` before the command of a step:

| `--with` | Report shows | The step also fails for |
|---|---|---|
| **`memcheck`** | Invalid accesses, uninitialized values, and leaks | **Each memory error** |
| **`helgrind`** | Data shared by threads without a lock | **Each thread error** |
| `gdb` | The functions that were running when it crashed | - |
| `strace` | Number of the system calls and the time in them, also while waiting | - |
| `ltrace` | Calls of library functions | - |
| `tcpdump` | Packets of each network connection | - |
| `usbmon` | Transfers of each USB device | - |

The most important lines are in the report. The whole output is in `run-001/profiling/`, for example `network.pcap` for Wireshark.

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

!!! note "Slow, and only for programs of the server"
    `memcheck` and `helgrind` make a program many times slower, so set `--timeout`, and do not use them for tests of time. For a tool on the board, use `step packets --ssh "..."`.

!!! danger "Packets can contain secrets"
    `tcpdump` and `usbmon` record everything on the server while the step runs, also the data of others. The `.pcap` file stays in the result folder and is never published.

## Packet Analysis

<br/>

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Wireshark** | A program with a window that shows what is in each packet |
    | **tshark** | Wireshark for the terminal, so a test can use it |
    | **`.pcap`** | A file with recorded packets. `tcpdump` writes it, and both read it |
    | **Retransmission** | A packet that was sent again, because no answer came |
    | **Endpoint** | One direction of a USB connection, such as "data to the computer" |

!!! question "Why is this important"
    A test sees only that data is missing. The packets show **who** did not send it: the server, the board, or the connection between them.

| Part | State |
|---|---|
| Record with `--with tcpdump` or `--with usbmon` | Implemented, not tried with a real board yet |
| Look at `run-001/profiling/network.pcap` in Wireshark | Copy the file to your PC |
| Check the packets in a test with `tshark`, as `FIXTURE-006` | **Planned** |

```mermaid
flowchart LR
    NET["Network"] --> TD["tcpdump"]
    USB["USB"] --> UM["usbmon"]
    TD & UM --> CAP["Recorded packets <br/> .pcap"]
    OLD["Saved file <br/> for mock"] --> CAP
    CAP --> TS["TSHARK <br/> counts and filters <br/> planned"]
    TS --> RES["Passed or failed"]
    CAP -.->|after a failure| WS["Wireshark <br/> you look at it"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class NET,USB,OLD entry
    class TD,UM,CAP mcp
    class TS focus
    class RES,WS result
```

You can use these commands by hand, after `sudo apt install tshark`:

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

To record on a Linux board itself, run `tcpdump -i eth0 -c 1000 -w /tmp/board.pcap` there, and copy the file. It shows what the board really received.

!!! warning "Limits"
    The packets are recorded on the computer, not on the wire, so electrical problems are not visible. Use an [oscilloscope or logic analyzer](test-equipment.md) for these. In WSL, `usbmon` is not possible.

!!! info "Read more"
    Blog, in Korean: [tcpdump](https://ahyuo79.blogspot.com/2015/09/tcpdump.html) · [USB with Wireshark](https://ahyuo79.blogspot.com/2016/04/wireshark-usb.html) · [USB transfers in Linux](https://ahyuo79.blogspot.com/2014/11/usb-host-gadget-debug-2.html) · [RTSP and H.264 with Wireshark](https://ahyuo79.blogspot.com/2016/12/wireshark-rtsp-h264.html)

## In a Fixture

<br/>

A fixture starts and stops `strace`, `vmstat`, or `tcpdump` around a test, so that the test itself can check what they have recorded: `CT-TOOL-001`, `CT-TOOL-002`, and `CT-NETWORK-002`. See [Fixtures](fixtures.md#test-tools-and-profiler-in-a-fixture).

## Setup

<br/>

`lnxdev-config --check` shows what is missing, and `lnxdev-config --check --install` installs it, see [Checklist](../mcp-server.md#checklist-of-the-tools). By hand:

```bash
sudo apt install gdb gdb-multiarch openocd valgrind strace ltrace tcpdump gtkwave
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

A tool that is missing or has no permission makes the step fail, and the log shows the reason.

!!! success "Next"
    Measure the performance with the [Profiler](profiler.md).

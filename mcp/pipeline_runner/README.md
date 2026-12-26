# Pipeline Runner

A pipeline connects **at least two steps**, runs them one after another, and reports the result. Repeating it is an option.
One test, also repeated, is not a pipeline: use `lnxdev-board-test run CT-UART-001 --repeat 10`.

Each pipeline has its own folder, so that everyone can manage it separately:

```text
pipeline_runner/
├── pipeline_runner.toml   # settings for all pipelines: where the tools are, where to report
├── *.py                   # source that runs them, only in the repository
└── board-a/
    ├── board-a.toml       # settings of this pipeline: board, firmware
    ├── board-a.sh         # its steps, from top to bottom
    └── README.md          # what it is for
```

Run it with `lnxdev-pipeline run board-a`, and see all of them with `lnxdev-pipeline list`.

## Rules

You decide what a pipeline does and how many there are. Only these rules apply:

1. The folder, the TOML file, and the script have the same name. Otherwise the pipeline does not run.
2. The TOML file has only settings, the script has the steps. A setting of the pipeline replaces the common one; its
   `tools` are searched before the common ones.
3. Do the work with `step`, so that each step gets a result and a log. The first step that fails ends the script.
4. A step that failed makes the run fail, even if the script goes on after it. A script with only one step does not start.
5. `on_failure` can only measure and read.
6. A pipeline for a real board needs the approval of the user before it runs.

| Purpose | Steps |
|---|---|
| CI: only build | `step build make`, and for example `step size --max .text=30000 size -A hello.elf` |
| CI / CD | `step build make` and `step flash` |
| CI / CD / CT | and tests, such as `step boot --expect "login:"` |
| CT: only test | two or more tests |

## Steps

| Step | Does |
|---|---|
| `step build make -j8` | Runs a command. Names with `build.` or `deploy.`, such as `build.kernel`, belong to that stage; others are tests |
| `step flash` | Flashes the `firmware` of the TOML file onto a virtual board, or onto a real board that has `openocd` in `devices.toml` |
| `step boot --power cycle --expect "login:"` | Switches the power off and on, and waits for the text on the UART |
| `step login --send $'root\n' --expect "# "` | Sends a text to the UART |
| `step memory --uart "cat /proc/meminfo" --min MemAvailable=100000` | Runs a command on the console and checks a number |
| `step link --ssh "ethtool eth0" --expect "Link detected: yes"` | Runs a command on the board through SSH |
| `step print --gdb "break print" --gdb "continue" --expect "print"` | Runs GDB commands |
| `step speed --with perf ./app` | Runs a command with a Linux tool: `perf`, `memcheck`, `helgrind`, `massif`, `callgrind`, `gprof`, `uftrace`, `strace`, `ltrace`, `gdb`, `time`, `vmstat`, `tcpdump`, or `usbmon` |
| `step hot-spots --profile 3` | Measures where the firmware spends its time, on a virtual board or on a real one with `openocd` |

Steps always run one after another. Each one can have `--timeout SECONDS`, and `--pause SECONDS` to wait before it
starts, for example `step flash --pause 2` or `step echo --pause 5 --send "#" --expect "#"`. The script knows the folders of `server.toml`, such as `$PROJECT_DIR` and
`$MCP_DIR`, and also `$DEVICE`, `$FIRMWARE`, and `$RUN_DIR`.

## Example

```toml
# board-a/board-a.toml
device = "board-a"
report = ["local-llm"]
```

```bash
# board-a/board-a.sh
on_failure() {
    step supply --power measure
}

step boot --power cycle --expect "login:" --timeout 60
step login --send $'root\n' --expect "# "
step memory --uart "cat /proc/meminfo" --min MemAvailable=100000
```

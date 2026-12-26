"""Pipelines that reach a board in different ways, run by the command without MCP.

The board is a shell on a pseudo terminal, like a Linux serial console, and the power supply is a small SCPI server.
"""

import json
import os
import pty
import shutil
import signal
import socketserver
import subprocess
import sys
import termios
import threading
import time
from pathlib import Path

import pytest

FIRMWARE = Path(__file__).parents[2] / "examples" / "firmware"
TOOLS = ("qemu-system-arm", "arm-none-eabi-as", "arm-none-eabi-ld", "make")
MISSING = [tool for tool in TOOLS if not shutil.which(tool)]
needs_board = pytest.mark.skipif(bool(MISSING) and "CI" not in os.environ, reason=f"not installed: {MISSING}")


class Supply(socketserver.ThreadingTCPServer):
    """Prints the boot message on the UART of the board when its output is switched on."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, uart):
        super().__init__(("127.0.0.1", 0), SupplyHandler)
        self.uart, self.current, self.on, self.commands, self.error = uart, 0.1, True, [], "0,No error"


class SupplyHandler(socketserver.StreamRequestHandler):
    def handle(self):
        supply = self.server
        for line in self.rfile:
            command = line.decode().strip()
            supply.commands.append(command)
            if command == "OUTP ON" and supply.uart is not None:
                os.write(supply.uart, b"U-Boot\r\nlogin: ")
            if command.startswith("OUTP"):
                supply.on = command.endswith("ON")
            answers = {
                "SYST:ERR?": supply.error,
                "MEAS:VOLT?": "+5.01E+00" if supply.on else "0",
                "MEAS:CURR?": f"{supply.current if supply.on else 0}",
            }
            if command in answers:
                self.wfile.write(answers[command].encode() + b"\n")


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "devices.toml"
    path.write_text(
        f'lock_dir = "{tmp_path}"\nresult_dir = "{tmp_path}/result"\n[devices.sim-1]\ntarget = "qemu-mps2-an385"\n'
    )

    def add(text):
        with path.open("a") as file:
            file.write("\n" + text.replace("DIR", str(tmp_path)) + "\n")

    return add


@pytest.fixture
def run(tmp_path):
    def command(*arguments):
        return [sys.executable, "-m", "pipeline_runner.pipeline_cli", *arguments]

    def _run(*arguments, start=False):
        environment = {**os.environ, "LNXDEV_MCP_CONFIG": str(tmp_path / "devices.toml")}
        options = {"env": environment, "stdin": subprocess.DEVNULL, "text": True}
        if start:
            return subprocess.Popen(command(*arguments), stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
        return subprocess.run(command(*arguments), capture_output=True, timeout=60, **options)

    return _run


@pytest.fixture
def console(tmp_path, config):
    """A shell on a serial console that echoes, connected to board-l through a second pseudo terminal."""
    pid, shell = pty.fork()
    if pid == 0:
        os.environ["PS1"] = "board# "
        os.execv("/bin/sh", ["sh", "-i"])
    line, port = os.openpty()
    settings = termios.tcgetattr(port)
    settings[3] &= ~(termios.ECHO | termios.ICANON | termios.ISIG)
    settings[1] &= ~termios.OPOST
    settings[0] &= ~termios.ICRNL
    termios.tcsetattr(port, termios.TCSANOW, settings)

    def copy(source, target):
        try:
            while data := os.read(source, 4096):
                os.write(target, data)
        except OSError:
            pass

    for pair in ((shell, line), (line, shell)):
        threading.Thread(target=copy, args=pair, daemon=True).start()
    config(f'[devices.board-l]\nserial = "{os.ttyname(port)}"')
    yield
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)


def report(result):
    assert result.stdout, result.stderr
    return json.loads(result.stdout)


def steps(result, number=0):
    return {f"{step['stage']}.{step['name']}": step for step in report(result)["runs"][number]["steps"]}


@needs_board
def test_continuous_builds_only_after_a_change(config, run, tmp_path):
    project = tmp_path / "firmware"
    shutil.copytree(FIRMWARE, project, ignore=shutil.ignore_patterns("*.elf", "*.o"))
    (project / ".gitignore").write_text("*.elf\n*.o\ncount\n")

    def git(*arguments):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments], cwd=project, check=True)

    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "test")
    # The third run changes the source, the fifth one fails.
    script = """echo x >> count; n=$(wc -l < count); [ $n != 3 ] || touch new.txt; [ $n != 5 ]"""
    config(f"""
[pipelines.ct]
directory = "{project}"
device = "sim-1"
firmware = "hello.elf"
build = {{ firmware = {{ command = ["make"] }} }}
test = {{ boot = {{ expect = "tick" }}, count = {{ command = ["sh", "-c", {json.dumps(script)}] }} }}
""")
    result = run("run", "ct", "--json", "--continuous", "--repeat", "6")
    assert result.returncode == 1, result.stdout + result.stderr
    built = [steps(result, number)["build.firmware"]["status"] for number in range(6)]
    assert built == ["passed", "skipped", "skipped", "passed", "skipped", "passed"]
    second = steps(result, 1)
    assert second["deploy.flash"]["failure"] == "Same build as in the run before."
    assert second["test.boot"]["status"] == "passed"  # the board was reset, so this output is new
    assert Path(second["test.boot"]["log"]).read_text().count("Hello") <= 1

    # Shorter than any run: a run on the virtual board can end within 0.1 seconds.
    assert report(run("run", "ct", "--json", "--minutes", "0.00001"))["statistics"]["runs"] == 1
    assert run("run", "ct", "--minutes", "0").returncode == 2


def test_uart_commands(config, console, run, tmp_path):
    config("""
[pipelines.info]
directory = "DIR"
device = "board-l"
[pipelines.info.test]
memory = { uart_command = ["cat", "/proc/meminfo"], values = { MemTotal = { min = 1000 } } }
quoting = { uart_command = ["echo", "a b;$HOME'"], expect = "a b;$HOME'" }
long = { uart_command = ["seq", "20000"], expect = "\\n19999\\n" }
missing = { uart_command = ["no-such-tool"], values = { x = { min = 1 } } }
silent = { uart_command = ["true"] }
last = { uart_command = ["printf", "42"], values = { number = { max = 42 } } }

[pipelines.bad]
directory = "DIR"
device = "board-l"
test = { code = { uart_command = ["sh", "-c", "echo broken; exit 3"] }, later = { uart_command = ["true"] } }

[pipelines.limit]
directory = "DIR"
device = "board-l"
test = { memory = { uart_command = ["cat", "/proc/meminfo"], values = { MemTotal = { max = 1 } } }, end = { command = ["true"] } }

[pipelines.hang]
directory = "DIR"
device = "board-l"
test = { hang = { uart_command = ["sleep", "60"], timeout_seconds = 1 }, end = { command = ["true"] } }
""")
    refused = run("run", "info")
    assert refused.returncode == 2 and "approval" in refused.stderr

    result = run("run", "info", "--approved", "--json", "--repeat", "2")
    assert result.returncode == 0, result.stdout + result.stderr
    assert report(result)["board"] == "HIL board-l" and report(result)["statistics"]["runs"] == 2
    folder = Path(report(result)["folder"])
    assert folder.parent == tmp_path / "result" and folder.name.endswith("-info")
    assert {path.name for path in folder.iterdir()} == {"report.json", "report.md", "run-001", "run-002"}
    assert json.loads((folder / "report.json").read_text())["statistics"]["runs"] == 2
    done = steps(result, 1)
    assert [step["status"] for step in done.values()] == ["passed", "passed", "passed", "skipped", "passed", "passed"]
    assert done["test.memory"]["values"]["MemTotal"] > 1000
    assert "not available" in done["test.missing"]["failure"]
    assert done["test.last"]["values"] == {"number": 42}
    assert Path(done["test.long"]["log"]).read_text().split() == [str(number) for number in range(1, 20001)]
    assert "printf" not in Path(done["test.memory"]["log"]).read_text()

    bad = run("run", "bad", "--approved", "--json", "--repeat", "3", "--stop-on-failure")
    assert bad.returncode == 1 and report(bad)["statistics"]["runs"] == 1
    assert steps(bad)["test.code"]["failure"] == "Exit code 3."
    assert Path(steps(bad)["test.code"]["log"]).read_text() == "broken\n"
    saved = json.loads((Path(report(bad)["folder"]) / "report.json").read_text())
    assert saved["failed_runs"] == ["run-001"] and saved["statistics"]["failures_by_step"] == {"test.code": 1}
    assert steps(bad)["test.later"]["status"] == "skipped"

    assert "above 1." in steps(run("run", "limit", "--approved", "--json"))["test.memory"]["failure"]

    assert "did not end" in steps(run("run", "hang", "--approved", "--json"))["test.hang"]["failure"]
    assert run("run", "info", "--approved").returncode == 0  # the console can be used again


def test_ssh_commands(config, run, tmp_path, monkeypatch):
    """ssh is a script that behaves like it: the board refuses the first two logins, as during a boot."""
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "ssh").write_text(f"""#!/bin/sh
while [ "$1" != -- ]; do shift; done
echo "$2: $3" >> {tmp_path}/calls
[ "$2" != root@locked ] || {{ echo "root@locked: Permission denied (publickey)."; exit 255; }}
[ $(wc -l < {tmp_path}/calls) -gt 2 ] || {{ echo "ssh: Could not resolve hostname"; exit 255; }}
exec sh -c "$3"
""")
    (tools / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    config("""
[devices.board-s]
ssh = "root@board.example"
[devices.board-k]
ssh = "root@locked"
[devices.board-n]
serial = "/dev/null"

[pipelines.net]
directory = "DIR"
device = "board-s"
[pipelines.net.test]
link = { ssh_command = ["echo", "Speed: 1000 $HOME;"], expect = "$HOME;", values = { Speed = { min = 1000 } } }
missing = { ssh_command = ["no-such-tool"] }
hang = { ssh_command = ["sleep", "60"], timeout_seconds = 1 }

[pipelines.locked]
directory = "DIR"
device = "board-k"
test = { login = { ssh_command = ["true"] }, end = { command = ["true"] } }

[pipelines.wrong]
directory = "DIR"
device = "board-n"
test = { login = { ssh_command = ["true"] }, end = { command = ["true"] } }
""")
    done = steps(run("run", "net", "--approved", "--json"))
    assert done["test.link"]["failure"] == "" and done["test.link"]["values"] == {"Speed": 1000}
    assert done["test.missing"]["status"] == "skipped"
    assert "did not end within 1 seconds" in done["test.hang"]["failure"]
    calls = (tmp_path / "calls").read_text()
    assert calls.count("echo") == 1  # only the login is repeated, never the command
    assert "Permission denied" in steps(run("run", "locked", "--approved", "--json"))["test.login"]["failure"]
    assert "through SSH: true" in run("list").stdout

    config('[devices.bad]\nssh = "-oProxyCommand=x"')
    assert "must look like root@board.example" in run("run", "locked", "--approved").stderr


def test_uart_log_of_the_whole_run(config, console, run):
    """The board crashes during a step that does not look at the UART."""
    config("""
[pipelines.crash]
directory = "DIR"
device = "board-l"
[pipelines.crash.test]
start = { uart_command = ["sh", "-c", "(sleep 0.3; echo Kernel panic - not syncing) &"] }
network = { command = ["sh", "-c", "sleep 1; exit 1"] }
""")
    done = steps(run("run", "crash", "--approved", "--json"))
    assert done["test.network"]["status"] == "failed" and not done["test.network"]["issues"]
    found = done["diagnose.uart"]
    [issue] = found["issues"]  # not the echo of the command
    assert issue["text"].endswith("Kernel panic - not syncing") and "printf" not in issue["text"]
    assert "Kernel panic" in Path(found["log"]).read_text()
    assert "Kernel panic" in run("run", "crash", "--approved", "--repeat", "100000", "--stop-on-failure").stdout


@pytest.fixture
def powered(tmp_path, config):
    """board-p with a serial line and a power supply."""
    master, slave = os.openpty()
    settings = termios.tcgetattr(slave)
    settings[3] &= ~(termios.ECHO | termios.ICANON)
    termios.tcsetattr(slave, termios.TCSANOW, settings)
    supply = Supply(master)
    threading.Thread(target=supply.serve_forever, args=(0.05,), daemon=True).start()
    config(f"""
[devices.psu-1]
scpi = "127.0.0.1:{supply.server_address[1]}"
[devices.board-p]
serial = "{os.ttyname(slave)}"
power = {{ supply = "psu-1", channel = 2, max_current = 0.5 }}

[pipelines.power]
directory = "DIR"
device = "board-p"
[pipelines.power.test]
on = {{ power = "cycle", off_seconds = 0.1, expect = "login:", timeout_seconds = 3, values = {{ voltage = {{ min = 4.8, max = 5.2 }} }} }}
[pipelines.power.check]
supply = {{ power = "measure" }}
probe = {{ command = ["sh", "-c", "echo rail 3.3"], values = {{ rail = {{ min = 3.2 }} }}, uses = ["board-x"] }}
[devices.board-x]
""")
    yield supply
    supply.shutdown()
    supply.server_close()
    os.close(master)
    os.close(slave)


def test_a_test_gets_the_uart_for_its_step(powered, run, config, tmp_path):
    """Steps run one after another, so the runner must not hold the USB-UART while a test uses it."""
    code = "import re, serial, sys; path = re.search('serial = \"(/dev/pts/.*)\"', open(sys.argv[1]).read())[1]; serial.Serial(path, exclusive=True).close()"
    opens = f'command = ["{sys.executable}", "-c", """{code}""", "DIR/devices.toml"'
    config(f"""
[pipelines.shared]
directory = "DIR"
device = "board-p"
[pipelines.shared.test]
before = {{ power = "cycle", off_seconds = 0.1, expect = "login:", timeout_seconds = 3 }}
own = {{ {opens}, "lnxdev-pytest"] }}
after = {{ power = "cycle", off_seconds = 0.1, expect = "login:", timeout_seconds = 3 }}
other = {{ {opens}] }}
""")
    result = run("run", "shared", "--approved", "--json")
    done = steps(result)
    assert [done[f"test.{name}"]["status"] for name in ("before", "own", "after")] == ["passed"] * 3, result.stdout
    assert done["test.other"]["status"] == "failed"  # any other program is still kept out
    [log] = tmp_path.glob("result/*/run-001/logs/_uart.log")
    assert log.read_text().count("login:") == 2  # also what came before the port was given away


def test_a_job_waits_until_the_device_is_free():
    from main_mcp.locks import DeviceBusy, when_free

    calls = []

    def start():
        calls.append(1)
        if len(calls) < 3:
            raise DeviceBusy("in use")
        return "started"

    assert when_free(start, 5) == "started" and len(calls) == 3
    calls.clear()
    with pytest.raises(DeviceBusy):
        when_free(start, 0)


def test_power_cycle(powered, run):
    result = run("run", "power", "--approved", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    done = steps(result)
    assert done["test.on"]["values"] == {"voltage": 5.01}
    assert "login:" in Path(done["test.on"]["log"]).read_text()
    assert done["check.supply"]["status"] == done["check.probe"]["status"] == "skipped"  # nothing had failed
    switched = [command for command in powered.commands if command.startswith(("INST", "OUTP"))]
    assert switched == ["INST:NSEL 2", "OUTP OFF", "OUTP ON"]


def test_output_of_an_earlier_run_does_not_count(powered, config, run):
    config("""
[pipelines.boot]
directory = "DIR"
device = "board-p"
test = { on = { power = "cycle", off_seconds = 0.1 }, boot = { expect = "login:", timeout_seconds = 2 } }
""")
    command = run("run", "boot", "--approved", "--json", "--repeat", "2", start=True)
    deadline = time.monotonic() + 20
    while powered.commands.count("OUTP ON") < 1:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    time.sleep(0.05)
    powered.uart = None  # the board starts once and is silent in the second run
    output, _ = command.communicate(timeout=30)
    first, second = (step["steps"][1] for step in json.loads(output)["runs"])
    assert first["status"] == "passed" and second["status"] == "failed"
    assert "login:" not in Path(second["log"]).read_text()


def test_no_boot_is_followed_by_the_checks(powered, run):
    powered.uart = None  # the board stays silent
    result = run("run", "power", "--approved", "--json")
    assert result.returncode == 1
    done = steps(result)
    assert "did not appear" in done["test.on"]["failure"]
    assert done["check.supply"]["status"] == "passed" and "voltage: 5.01 V" in Path(done["check.supply"]["log"]).read_text()
    assert done["check.probe"]["values"] == {"rail": 3.3}


def test_short_circuit_switches_off(powered, run):
    powered.uart, powered.current = None, 3.0
    result = run("run", "power", "--approved", "--json")
    assert result.returncode == 1
    assert "above the limit" in steps(result)["test.on"]["failure"]
    assert not powered.on


def test_supply_errors_and_instruments_in_use(powered, run, tmp_path):
    powered.error = '-113,"Undefined header"'
    assert "Undefined header" in steps(run("run", "power", "--approved", "--json"))["test.on"]["failure"]

    powered.commands.clear()
    with subprocess.Popen([sys.executable, "-m", "main_mcp.main_mcp", "use", "psu-1", "sh", "-c", "echo; read x"],
        stdin=-1,
        stdout=-1,
        env={**os.environ, "LNXDEV_MCP_CONFIG": str(tmp_path / "devices.toml")},
    ) as other:
        other.stdout.readline()
        result = run("run", "power", "--approved")
        assert result.returncode == 2 and "psu-1 is locked by terminal" in result.stdout, result.stdout + result.stderr
        other.communicate(b"\n")
    assert len(list((tmp_path / "result").iterdir())) == 1  # nothing for the run that did not start
    assert not powered.commands


def test_interrupt_releases_the_board_and_ends_the_commands(config, run, tmp_path):
    config("""
[pipelines.long]
directory = "DIR"
device = "sim-1"
test = { long = { command = ["sh", "-c", "echo $$ > pid; exec sleep 60"] }, end = { command = ["true"] } }

[pipelines.short]
directory = "DIR"
device = "sim-1"
test = { short = { command = ["true"] }, end = { command = ["true"] } }
""")
    with run("run", "long", start=True) as process:
        deadline = time.monotonic() + 15
        while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text().strip():
            assert time.monotonic() < deadline
            time.sleep(0.05)
        busy = run("run", "short")
        assert busy.returncode == 2 and "locked by lnxdev-pipeline" in busy.stderr
        with run("run", "short", "--wait", "30", start=True) as waiting:
            assert "Waiting" in waiting.stderr.readline()
            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=15)
            assert process.returncode == 130 and "Interrupted" in output
            output, _ = waiting.communicate(timeout=30)
            assert waiting.returncode == 0 and "MOCK sim-1: 0 of 1 runs failed" in output
    pid = (tmp_path / "pid").read_text().strip()
    deadline = time.monotonic() + 5
    while Path(f"/proc/{pid}").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not Path(f"/proc/{pid}").exists()


@needs_board
def test_virtual_board_needs_no_approval(config, run, tmp_path):
    for name in ("Makefile", "hello.s"):
        shutil.copy(FIRMWARE / name, tmp_path)
    config("""
[pipelines.hello]
directory = "DIR"
device = "sim-1"
firmware = "hello.elf"
build = { firmware = { command = ["make", "hello.elf"] } }
[pipelines.hello.test]
boot = { power = "cycle", expect = "tick" }
supply = { power = "measure" }
echo = { send = "#", expect = "#" }
""")
    listed = run("list")
    assert "hello: MOCK sim-1" in listed.stdout and "test.boot: power cycle, expect 'tick'" in listed.stdout
    result = run("run", "hello")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "deploy.flash" in result.stdout and "skipped  test.supply" in result.stdout
    assert "Unknown pipeline" in run("run", "other").stderr


@pytest.mark.parametrize(
    ("device", "message"),
    [
        ('[devices.a]\npower = { supply = "psu", max_current = 1 }', "needs a supply"),
        ('[devices.psu]\nscpi = "h:1"\n[devices.a]\npower = { supply = "psu" }', "needs max_current"),
        ('[devices.psu]\nscpi = "| rm"', "must look like"),
        ('[devices.psu]\nscpi = "h:1"\nserial = "/dev/x"', "cannot also be a board"),
    ],
)
def test_bad_devices(config, run, device, message):
    config(f'{device}\n[pipelines.one]\ndirectory = "DIR"\ndevice = "sim-1"\ntest = {{ a = {{ expect = "x" }} }}')
    result = run("list")
    assert result.returncode == 2 and message in result.stderr


def test_list_with_a_board_of_another_server(config, run):
    config('[pipelines.one]\ndirectory = "DIR"\ndevice = "board-z"\ntest = { a = { expect = "x" } }')
    result = run("list")
    assert result.returncode == 0 and "board-z is not in devices.toml" in result.stdout, result.stderr

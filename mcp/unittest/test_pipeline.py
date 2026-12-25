"""Pipelines through the MCP server."""

import asyncio
import json
import os
import shutil
import time
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from main_mcp import config
from pipeline_runner.pipeline import check_values, find_issues

FIRMWARE = Path(__file__).parents[2] / "examples" / "firmware"
TOOLS = ("qemu-system-arm", "arm-none-eabi-as", "arm-none-eabi-ld", "make", "gdb-multiarch")
MISSING = [tool for tool in TOOLS if not shutil.which(tool)]
needs_board = pytest.mark.skipif(bool(MISSING) and "CI" not in os.environ, reason=f"not installed: {MISSING}")


@pytest.fixture
def configure(tmp_path, connect):
    def _configure(text):
        with (tmp_path / "devices.toml").open("a") as config:
            config.write("\n" + text.replace("DIR", str(tmp_path)))

    return _configure


def shell(script, **settings):
    extra = "".join(f", {key} = {value}" for key, value in settings.items())
    return f'{{ command = ["sh", "-c", {json.dumps(script)}]{extra} }}'


async def ok(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def error(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert result.is_error
    return result.content[0].text


def statuses(report):
    return {f"{step['stage']}.{step['name']}": step["status"] for step in report["steps"]}


def test_steps_run_one_after_another(connect, configure, tmp_path):
    # Each step fails if another step of the same run is active, or if the order is wrong.
    def alone(name, before=""):
        return shell(f"mkdir busy && sleep 0.2 && [ \"$(cat order)\" = '{before}' ] && printf {name} >> order; rmdir busy")

    def meet(mine, other):
        return shell(f"touch {mine}; until [ -e {other} ]; do sleep 0.05; done", timeout_seconds=10)

    configure(f"""
[pipelines.one]
directory = "DIR"
build = {{ first = {shell("touch order")}, b = {alone("b")}, a = {alone("a", "b")} }}
deploy = {{ copy = {alone("c", "ba")} }}
test = {{ e = {alone("e", "bac")}, d = {alone("d", "bace")}, meet = {meet("one", "two")} }}

[pipelines.two]
directory = "DIR"
build = {{ meet = {meet("two", "one")}, end = {shell("true")} }}
""")

    async def scenario():
        async with connect("claude") as claude:
            [one, _] = (await ok(claude, "get_pipelines"))["result"]
            assert (one["build"], one["deploy"], one["test"]) == (["first", "b", "a"], ["copy"], ["e", "d", "meet"])

            first = await ok(claude, "run_pipeline", pipeline="one")
            assert not first["finished"]
            assert "still running" in await error(claude, "run_pipeline", pipeline="one")
            second = await ok(claude, "run_pipeline", pipeline="two")  # different pipelines run at the same time
            for run in (first, second):
                report = await ok(claude, "get_pipeline_result", run_id=run["run_id"], wait_seconds=20)
                assert report["finished"] and report["passed"], report
                assert set(statuses(report).values()) == {"passed"}
            assert "Unknown pipeline" in await error(claude, "run_pipeline", pipeline="three")
            assert "No pipeline run" in await error(claude, "get_pipeline_result", run_id=9)

    asyncio.run(scenario())
    assert (tmp_path / "order").read_text() == "baced"


def test_failure_stops_later_stages_and_reports_issues(connect, configure, tmp_path):
    log = "main.c:3: warning: unused variable; main.c:9: error: expected ';'; ok; 0 errors"
    script = "; ".join(f"echo {json.dumps(line)}" for line in log.split("; "))
    configure(f"""
[pipelines.one]
directory = "DIR"
build = {{ bad = {shell(script + "; exit 2")}, next = {shell("touch deployed")} }}
deploy = {{ copy = {shell("touch deployed")} }}
check = {{ hint = {shell("touch deployed")} }}

[pipelines.slow]
directory = "DIR"
build = {{ slow = {shell("sleep 60 & wait", timeout_seconds=1)}, next = {shell("true")} }}
""")

    async def scenario():
        async with connect("claude") as claude:
            report = await ok(claude, "run_pipeline", pipeline="one", wait_seconds=20)
            assert report["finished"] and not report["passed"]
            assert statuses(report) == {
                "build.bad": "failed", "build.next": "skipped", "deploy.copy": "skipped", "check.hint": "skipped",
            }  # fmt: skip
            bad = report["steps"][0]
            [slow, _] = (await ok(claude, "run_pipeline", pipeline="slow", wait_seconds=20))["steps"]
            assert bad["failure"] == "Exit code 2."
            assert [(issue["level"], issue["line"]) for issue in bad["issues"]] == [("error", 2), ("warning", 1)]
            assert "expected" in bad["log_end"] and "expected" in Path(bad["log"]).read_text()
            assert slow["failure"] == "Stopped after 1 seconds."
            return Path(bad["log"])

    log_file = asyncio.run(scenario())
    assert not (tmp_path / "deployed").exists()
    assert not log_file.exists()  # deleted when the connection closed


def test_worktrees_and_results(connect, configure, tmp_path):
    config = tmp_path / "devices.toml"
    config.write_text(f'result_dir = "{tmp_path}/result"\n' + config.read_text())
    for name in ("project-claude", "project-codex"):
        (tmp_path / name).mkdir()
    configure(f"""
[pipelines.one]
directory = "DIR/{{worktree}}"
build = {{ where = {shell("pwd; sleep 0.5")} }}
test = {{ unit = {shell("echo tested")} }}
""")

    async def scenario():
        async with connect("claude") as claude:
            assert "needs the directory name" in await error(claude, "run_pipeline", pipeline="one")
            assert "needs the directory name" in await error(claude, "run_pipeline", pipeline="one", worktree="../x")
            names = ("project-claude", "project-codex")
            runs = [await ok(claude, "run_pipeline", pipeline="one", worktree=name) for name in names]
            for name, run in zip(names, runs, strict=True):
                report = await ok(claude, "get_pipeline_result", run_id=run["run_id"], wait_seconds=20)
                assert report["passed"] and report["directory"] == str(tmp_path / name)
                assert Path(report["steps"][0]["log"]).read_text().strip() == str(tmp_path / name)

    asyncio.run(scenario())
    jobs = list((tmp_path / "result").iterdir())  # kept after the connection has closed
    assert len(jobs) == 2 and all("-one" in job.name for job in jobs)  # also when both start in the same second
    for job in jobs:
        assert json.loads((job / "report.json").read_text())["statistics"]["runs"] == 1
        files = {str(path.relative_to(job)) for path in job.rglob("*") if path.is_file()}
        run = "run-001"
        assert files == {"report.json", "report.md", f"{run}/build/where.log", f"{run}/test/unit.log", f"{run}/reports/report.json"}
        assert json.loads((job / run / "reports" / "report.json").read_text())["passed"]


def test_same_pipeline_of_two_agents_runs_once(connect, configure):
    configure(f"""
[pipelines.one]
directory = "DIR"
build = {{ wait = {shell("until [ -e go ]; do sleep 0.05; done", timeout_seconds=20)} }}
test = {{ end = {shell("true")} }}
""")

    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            await ok(claude, "run_pipeline", pipeline="one")
            async with asyncio.timeout(10):
                while not (jobs := (await ok(codex, "get_job_status"))["result"]) or not jobs[0]["progress"]:
                    await asyncio.sleep(0.05)
            assert jobs[0]["resource"].startswith("pipeline/one in ")
            assert jobs[0]["progress"] == "run-001, build.wait"
            assert "is locked by pipeline" in await error(codex, "run_pipeline", pipeline="one")
            Path(jobs[0]["resource"].split(" in ")[1], "go").touch()
            assert (await ok(claude, "get_pipeline_result", run_id=1, wait_seconds=20))["passed"]
            assert (await ok(codex, "run_pipeline", pipeline="one", wait_seconds=20))["passed"]

    asyncio.run(scenario())


def test_old_name_of_the_result_directory(connect, configure, tmp_path):
    config = tmp_path / "devices.toml"
    config.write_text('artifacts_dir = "/tmp"\n' + config.read_text())
    configure(f'[pipelines.one]\ndirectory = "DIR"\nbuild = {{ a = {shell("true")}, b = {shell("true")} }}')

    async def scenario():
        async with connect("claude") as claude:
            assert "now called result_dir" in await error(claude, "run_pipeline", pipeline="one")

    asyncio.run(scenario())


def test_commands_end_with_the_connection(connect, configure, tmp_path):
    configure(f"""
[pipelines.one]
directory = "DIR"
build = {{ long = {shell("echo $$ > pid; exec sleep 60")}, next = {shell("true")} }}
""")

    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "run_pipeline", pipeline="one")
            async with asyncio.timeout(10):
                while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text().strip():
                    await asyncio.sleep(0.05)

    start = time.monotonic()
    asyncio.run(scenario())
    pid = (tmp_path / "pid").read_text().strip()
    deadline = time.monotonic() + 5
    while Path(f"/proc/{pid}").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not Path(f"/proc/{pid}").exists()
    assert time.monotonic() - start < 30


@needs_board
def test_build_flash_and_test_firmware(connect, configure, tmp_path):
    for name in ("Makefile", "hello.s"):
        shutil.copy(FIRMWARE / name, tmp_path)
    tests = """
boot = { expect = "tick" }
echo = { send = "#", expect = "#" }
gdb = { gdb = ["break print", "continue", "bt"], expect = "print" }
profile = { profile_seconds = 1 }
"""
    configure(f"""
[devices.sim-2]
target = "qemu-mps2-an385"

[pipelines.hello]
directory = "DIR"
device = "sim-1"
firmware = "hello.elf"
build = {{ firmware = {{ command = ["make", "hello.elf"] }} }}
[pipelines.hello.test]
{tests}
[pipelines.crash]
directory = "DIR"
device = "sim-2"
firmware = "crash.elf"
build = {{ firmware = {{ command = ["make", "crash.elf"] }} }}
[pipelines.crash.test]
alive = {{ send = "#", expect = "#", timeout_seconds = 2 }}
""")

    async def scenario():
        async with connect("claude") as claude:
            assert "Call lock_device" in await error(claude, "run_pipeline", pipeline="hello")
            for device in ("sim-1", "sim-2"):
                await ok(claude, "lock_device", device=device, purpose="pipeline")
            hello = await ok(claude, "run_pipeline", pipeline="hello")
            crash = await ok(claude, "run_pipeline", pipeline="crash")

            report = await ok(claude, "get_pipeline_result", run_id=hello["run_id"], wait_seconds=30)
            assert report["passed"], report
            assert list(statuses(report)) == [
                "build.firmware", "deploy.flash", "test.boot", "test.echo", "test.gdb", "test.profile",
            ]  # fmt: skip
            assert "delay" in Path(report["steps"][-1]["log"]).read_text()
            folders = [Path(step["log"]).parent.name for step in report["steps"]]
            assert folders == ["build", "deploy", "logs", "logs", "debug", "profiling"]

            report = await ok(claude, "get_pipeline_result", run_id=crash["run_id"], wait_seconds=30)
            assert report["finished"] and not report["passed"]
            assert statuses(report)["test.alive"] == "failed"
            diagnosis = report["steps"][-1]
            assert diagnosis["stage"] == "diagnose" and "HardFault" in diagnosis["failure"]

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ('directory = "src"', "absolute path"),
        ('directory = "/tmp"', "no steps"),
        ('directory = "/tmp"\nfirmware = "a.elf"', "needs a device"),
        ('directory = "/tmp"\nbuild = { a = { command = "make" } }', "list of texts"),
        ('directory = "/tmp"\nbuild = { a = { expect = "x" } }', "needs a command"),
        ('directory = "/tmp"\ntest = { a = { expect = "x" } }', "needs a device"),
        ('directory = "/tmp"\ntest = { a = { command = ["x"], expect = "x" } }', "cannot combine"),
        ('directory = "/tmp"\nbiuld = {}', "Unknown setting"),
        ('directory = "/tmp"\ntest = { a = { command = ["x"], name = "x" } }', "Unknown setting"),
        ('directory = "/tmp"\ndevice = "sim-1"\ntest = { a = { power = "burn" } }', "must be one of"),
        ('directory = "/tmp"\ndevice = "sim-1"\ncheck = { a = { power = "cycle" } }', "only measure"),
        ('directory = "/tmp"\ndevice = "sim-1"\ntest = { a = { uart_command = ["a\\nb"] } }', "line breaks"),
        ('directory = "/tmp"\ntest = { a = { command = ["x"], values = { b = { low = 1 } } } }', "with min, max"),
        ('directory = "/tmp"\ntest = { a = { command = ["x"] } }\ncheck = { a = { command = ["x"] } }', "both have"),
    ],
)
def test_bad_configuration(connect, configure, settings, message):
    configure(f"[pipelines.one]\n{settings}\n")

    async def scenario():
        async with connect("claude") as claude:
            assert message in await error(claude, "get_pipelines")

    asyncio.run(scenario())


def test_files_of_their_own(connect, configure, tmp_path):
    folder = tmp_path / "pipelines"

    def write(name, settings, script="step ok true\nstep end true"):
        (folder / name).mkdir()
        (folder / name / f"{name}.toml").write_text(settings)
        (folder / name / f"{name}.sh").write_text(script)

    folder.mkdir()
    config = tmp_path / "devices.toml"
    config.write_text(f'pipelines_dir = "{folder}"\n{config.read_text()}')
    configure('[pipelines.twice]\ndirectory = "DIR"\ntest = { step = { command = ["true"] } }\n')
    (folder / "pipeline_runner.toml").write_text(f'directory = "{tmp_path}"\n')
    write("good", "")
    write("twice", "")
    write("syntax", "directory =")
    write("setting", "color = 1")
    write("steps", '[test]\na = { command = ["true"] }')
    write("place", 'report = ["moon"]')
    write("tool", 'tools = ["/does/not/exist"]')
    (folder / "flat.toml").write_text("")
    (folder / "other").mkdir()
    (folder / "other" / "another.toml").write_text("")
    (folder / "notes.txt").write_text("not a pipeline")

    async def scenario():
        async with connect("claude") as claude:
            listed = {entry["name"]: entry["error"] for entry in (await ok(claude, "get_pipelines"))["result"]}
            assert listed.keys() == {
                "good", "twice", "syntax", "setting", "steps", "place", "tool", "flat", "other"
            } and not listed["good"]  # fmt: skip
            for name, reason in (
                ("twice", "defined twice"), ("syntax", "Cannot read"), ("setting", "color"), ("steps", "steps.sh"),
                ("place", "moon"), ("tool", "/does/not/exist"), ("flat", "flat/flat.toml"), ("other", "other.toml and other.sh"),
            ):  # fmt: skip
                assert reason in listed[name]
                assert reason in await error(claude, "run_pipeline", pipeline=name)
            assert (await ok(claude, "run_pipeline", pipeline="good", wait_seconds=20))["passed"]

    asyncio.run(scenario())


def test_stop(connect, configure, tmp_path):
    wait = "echo started; touch NAME; until [ -e go-NAME ]; do sleep 0.05; done"
    configure(f"""
[pipelines.tested]
directory = "DIR"
test = {{ first = {shell(wait.replace("NAME", "test"))}, second = {shell("true")} }}

[pipelines.deployed]
directory = "DIR"
deploy = {{ copy = {shell(wait.replace("NAME", "deploy"))} }}
test = {{ second = {shell("true")} }}

[pipelines.last]
directory = "DIR"
build = {{ first = {shell("true")} }}
deploy = {{ copy = {shell(wait.replace("NAME", "last"))} }}
""")

    async def started(name):
        async with asyncio.timeout(10):
            while not (tmp_path / name).exists():
                await asyncio.sleep(0.05)

    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "run_pipeline", pipeline="tested")
            await started("test")
            report = await ok(claude, "stop_pipeline", run_id=1)
            assert report["finished"] and report["stopped"] and not report["passed"]
            assert [step["status"] for step in report["steps"]] == ["skipped", "skipped"]
            assert report["steps"][0]["failure"] == "Stopped by stop_pipeline."
            assert Path(report["steps"][0]["log"]).read_text() == "started\n"
            assert not Path(report["folder"]).parent.joinpath("report.json").exists()  # no statistics
            assert (await ok(claude, "get_job_status"))["result"] == []

            for run_id, pipeline, file in ((2, "deployed", "deploy"), (3, "last", "last")):
                await ok(claude, "run_pipeline", pipeline=pipeline)
                await started(file)
                stopping = asyncio.create_task(ok(claude, "stop_pipeline", run_id=run_id))
                await asyncio.sleep(0.5)
                assert not stopping.done()  # a deployment is not cut off
                (tmp_path / f"go-{file}").touch()
                report = await stopping
                assert report["finished"] and statuses(report)["deploy.copy"] == "passed"
                assert (report["stopped"], report["passed"]) == ((True, False) if pipeline == "deployed" else (False, True))

            assert (await ok(claude, "stop_pipeline", run_id=3))["passed"]  # stopping it again changes nothing
            assert "No pipeline run 9" in await error(claude, "stop_pipeline", run_id=9)

    asyncio.run(scenario())


def test_find_issues():
    log = "\n".join(
        [
            "gcc -Wall -Werror -c main.c",
            "\x1b[31mERROR\x1b[0m i2c timeout",
            "WARN voltage low",
            "ERROR i2c timeout",
            "a.c:1: warning: unused [-Werror=unused]",
            "build finished: 0 errors, no warnings",
            "HardFault at 0x56",
            "ValueError: bad",
        ]
    )
    assert [(issue.level, issue.line, issue.count) for issue in find_issues(log)] == [
        ("error", 2, 2),
        ("error", 7, 1),
        ("error", 8, 1),
        ("warning", 3, 1),
        ("warning", 5, 1),
    ]


def test_check_values():
    text = "MemTotal:  900 kB\nMemAvailable:     512 kB\nvoltage: 4.9 V, current: 0.2 A\nvoltage: 5.1 V, current: -1e-3 A\n"
    limits = {"MemAvailable": {"min": 500}, "voltage": {"min": 5, "max": 5.2}, "current": {"max": 0.1}, "number": {}}
    assert check_values(text, limits) == (
        {"MemAvailable": 512, "voltage": 5.1, "current": -0.001, "number": 900},
        "",
    )
    values, failure = check_values(text, {"MemTotal": {"max": 100}, "Mem": {"min": 1}, "voltage": {"min": 6}})
    assert values == {"MemTotal": 900, "voltage": 5.1}
    assert failure == "MemTotal is 900, above 100. No value for Mem in the output. voltage is 5.1, below 6."


def test_folder_names(tmp_path, monkeypatch):
    path = tmp_path / "devices.toml"
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(path))
    (tmp_path / "pipelines").mkdir()
    step = 'test = { step = { command = ["true"] } }\n'
    for name, directory in (("file", "{project}/{worktree}"), ("typo", "{projekt}")):
        (tmp_path / "pipelines" / name).mkdir()
        (tmp_path / "pipelines" / name / f"{name}.toml").write_text(f'directory = "{directory}"\n')
        (tmp_path / "pipelines" / name / f"{name}.sh").write_text("step ok true")
    text = (
        'lock_dir = "{root}/run"\nresult_dir = "{result}"\npipelines_dir = "{root}/pipelines"\n'
        f'[folders]\nroot = "{tmp_path}"\nproject = "{{root}}/my-board"\nresult = "{{root}}/result"\n'
        '[local_llm]\nmodel = "test"\noutput_dir = "{result}/drafts"\n'
        f'[pipelines.table]\ndirectory = "{{project}}"\n{step}'
    )
    path.write_text(text)
    good, bad = config.load_pipelines()
    assert good["table"].directory == tmp_path / "my-board"
    assert config.select_worktree(good["file"], "a").directory == tmp_path / "my-board" / "a"
    assert good["file"].variables["PROJECT_DIR"] == f"{tmp_path}/my-board"
    assert bad.keys() == {"typo"} and "{projekt}" in bad["typo"]
    assert config.load_result_dir() == tmp_path / "result"
    path.write_text(text + 'build = { b = { command = ["{project}/run", "{print $1}", "{other}"] } }\n')
    assert config.load_pipeline("table").build[0].command == [f"{tmp_path}/my-board/run", "{print $1}", "{other}"]
    path.write_text(text)
    assert config.load_config().lock_dir == tmp_path / "run"
    assert config.load_local_llm_config().output_dir == f"{tmp_path}/result/drafts"

    for wrong in ('worktree = "/x"', 'a = "relative"', 'a = "{later}/x"\nlater = "/x"', "a = 1"):
        path.write_text(f'result_dir = "/x"\n[folders]\n{wrong}\n')
        with pytest.raises(ToolError, match="folders"):
            config.load_result_dir()


def test_settings_in_two_files(tmp_path, monkeypatch):
    folder, link = tmp_path / "configs", tmp_path / "devices.toml"
    folder.mkdir()
    (folder / "devices.toml").write_text('[devices.board-a]\n')
    (folder / "server.toml").write_text('lock_dir = "{mcp}"\nresult_dir = "{mcp}/result"\n[folders]\nmcp = "/mcp"\n')
    link.symlink_to(folder / "devices.toml")  # like ~/.config/linux-dev-mcp/devices.toml
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(link))
    loaded = config.load_config()
    assert loaded.lock_dir == Path("/mcp") and loaded.devices.keys() == {"board-a"}
    assert config.load_result_dir() == Path("/mcp/result")
    with pytest.raises(ToolError, match="server.toml"):
        config.load_local_llm_config()

    equipment = folder / "pytest.test_equipments.power_supply.toml"
    equipment.write_text('[equipment.psu-1]\nscpi = "psu.example:5025"\n')
    (folder / "devices.toml").write_text('[devices.board-a]\npower = { supply = "psu-1", max_current = 1 }\n')
    loaded = config.load_config()
    assert loaded.devices.keys() == {"board-a", "psu-1"} and loaded.devices["psu-1"].scpi == "psu.example:5025"
    for text, message in [
        ("[equipment.board-a]\n", "board-a is both in"),
        ('[equipment.board-b]\nserial = "/dev/ttyUSB0"\n', "power_supply.toml has serial, which is for a board"),
        ('[equipment.psu-1]\nscpi = "x"\n', "scpi of psu-1 in .*power_supply.toml"),
        ("[devices.scope-1]\n", "can only have"),
        ('[equipment.ftdi-1]\nusb_id = "6010"\n', "usb_id of ftdi-1"),
        ('[equipment.ftdi-1]\nserial_number = "A"\n', "needs a usb_id"),
        ("[equipment.ftdi-1]\ninput_only_pins = 2\n", "input_only_pins of ftdi-1"),
    ]:
        equipment.write_text(text)
        with pytest.raises(ToolError, match=message):
            config.load_config()
    equipment.write_text('[equipment.psu-1]\nscpi = "psu.example:5025"\n')
    other = folder / "pytest.test_equipments.saleae.toml"
    other.write_text("[equipment.saleae-1]\n")
    assert config.load_config().devices.keys() == {"board-a", "psu-1", "saleae-1"}
    other.write_text("[equipment.psu-1]\n")
    with pytest.raises(ToolError, match="psu-1 is both in .*power_supply.toml and in .*saleae.toml"):
        config.load_config()
    equipment.unlink()
    other.unlink()
    (folder / "devices.toml").write_text('[devices.board-a]\nequipments = ["ft2232"]\n')
    with pytest.raises(ToolError, match="has ft2232, which is in no"):
        config.load_config()

    (folder / "devices.toml").write_text('lock_dir = "/other"\n')
    with pytest.raises(ToolError, match="lock_dir is both in"):
        config.load_config()

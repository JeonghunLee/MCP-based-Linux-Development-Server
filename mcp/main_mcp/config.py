"""Device, pipeline, and local LLM configuration. It is read again for every tool call."""

import os
import re
import shlex
import tomllib
from dataclasses import dataclass, field, fields, replace
from fnmatch import fnmatchcase
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_PATH = Path("~/.config/lnxdev-mcp/devices.toml")
DEFAULT_LOCK_DIR = Path("~/workspace/mcp")
TARGETS = ("qemu-mps2-an385", "qemu-esp32")
STAGES = ("build", "deploy", "test", "check")
REPORTS = ("local-llm", "db-branch", "html", "docx")  # where a pipeline can also report; the result folder and the Main MCP always get the result
COMMON = "pipeline_runner.toml"  # in pipelines_dir: settings for all pipelines
COMMON_SETTINGS = {"directory", "tools", "report", "timeout_seconds"}
GITHUB_TOOLSETS = ("issues", "pull_requests")
EQUIPMENT_FILES = "pytest.test_equipments.*.toml"  # like the folders mcp/pytest/test_equipments/*
FIXTURE_MODES = ("mock", "hil")
TEST_ID = re.compile(r"CT-(\*|[A-Z0-9]+-(\d{3}|\*))")
TEST_GROUP = re.compile(r"[a-z][a-z0-9-]*")
PROFILERS = ("perf", "memcheck", "helgrind", "massif", "callgrind", "gprof", "uftrace", "strace", "ltrace", "gdb", "time", "vmstat", "tcpdump", "usbmon")
POWER = ("cycle", "on", "off", "measure")
GDB_ADDRESS = re.compile(r"[A-Za-z0-9.-]+:[0-9]{1,5}")  # GDB would run "| command" as a program
SSH_HOST = re.compile(r"(?:[A-Za-z0-9_][\w.-]*@)?[A-Za-z0-9][\w.-]*")  # ssh would read "-o..." as an option
DEVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
FOLDER = re.compile(r"\{([A-Za-z0-9_-]+)\}")  # the name of an entry in [folders]


@dataclass
class DeviceEntry:
    description: str
    target: str | None  # how to flash and reset the device, or None if that is not supported
    serial: str | None  # path of the serial port
    baudrate: int
    gdb: str | None  # host:port of a GDB server such as OpenOCD
    openocd: str | None = None  # path of an OpenOCD configuration; the server starts OpenOCD itself
    scpi: str | None = None  # host:port or serial port of an instrument
    ssh: str | None = None  # user@host of the Linux on the board; keys and ports come from ~/.ssh/config
    digilent: str | None = None  # "auto" or the serial number of a Digilent device
    usb_id: str | None = None  # "vendor:product" of an instrument, to see if it is connected
    serial_number: str | None = None  # needed only if several instruments have the same usb_id
    board: str = ""  # the product that an instrument is built into or connected to
    channels: dict[str, list[str]] = field(default_factory=dict)  # of an FTDI chip, and what each one can do
    input_only_pins: dict[str, str] = field(default_factory=dict)  # never use these pins as outputs, and why
    query: str = ""  # what an instrument with scpi measures, such as "MEAS:VOLT:DC?"
    logic2: str | None = None  # host:port of the automation server in the Saleae program Logic 2
    sample_rate: int = 10_000_000  # of a Saleae capture, digital
    analog_sample_rate: int = 625_000
    capture_seconds: float = 1.0
    limits: dict[str, dict[str, float]] = field(default_factory=dict)  # "min" and "max" of what the bench measures on a board
    drive: dict[str, list[int]] = field(default_factory=dict)  # levels that a Digilent gives to pins of a board, one after another
    allow_outputs: bool = False  # tests may drive the pins and supplies of this instrument
    equipments: list[str] = field(default_factory=list)  # instruments that a board is connected through; locked with it
    power: "PowerConfig | None" = None  # what switches the power of a board


@dataclass
class PowerConfig:
    supply: str  # a device with scpi
    channel: int | None
    max_current: float  # in ampere; above it, pipelines switch the output off


@dataclass
class DeviceConfig:
    lock_dir: Path
    devices: dict[str, DeviceEntry]


@dataclass
class DbBranchConfig:
    repository: str  # owner/name
    server: str  # the folder of this server, which everyone can see
    site: str  # address of the MkDocs site that shows the results; empty without one
    publish_details: bool  # also logs, error lines, and the summary
    former_names: list[str] = field(default_factory=list)  # names that this server had before, so that the site joins their results


@dataclass
class LocalLlmConfig:
    url: str
    model: str
    context_tokens: int
    timeout_seconds: int
    parallel_jobs: int
    queue: str  # "fifo" or "priority"
    queue_limit: int  # with this many waiting jobs, agents do the work themselves
    think: bool
    output_dir: str  # the only directory that the model's files are written to; empty to refuse them


@dataclass
class PipelineStep:
    """Runs a command, or else tests the device: power, a command on its console or through SSH, GDB, profiling, or UART text."""

    name: str
    command: list[str]
    gdb: list[str]
    profile_seconds: float
    send: str
    expect: str
    timeout_seconds: float
    uart_command: list[str]  # runs in the shell on the serial console of the board
    ssh_command: list[str]  # runs on the board through SSH, once the login works
    power: str  # "cycle", "on", "off", or "measure"
    off_seconds: float  # how long the power stays off in a cycle
    values: dict[str, dict[str, float]]  # limits "min" and "max" of numbers in the output
    uses: list[str]  # instruments that a command uses; the run locks them
    profiler: str = ""  # one of PROFILERS, which runs the command
    pause_seconds: float = 0  # the runner waits this long before the step


@dataclass
class PipelineConfig:
    name: str
    directory: Path  # {worktree} in it is replaced for each run
    device: str | None
    firmware: str | None  # flashed after the deploy steps
    build: list[PipelineStep]
    deploy: list[PipelineStep]
    test: list[PipelineStep]
    check: list[PipelineStep]  # only after a failure on the device, to find its cause
    report: list[str] = field(default_factory=list)  # some of REPORTS
    script: str = ""  # the text of <name>.sh, whose steps are known only when it runs, instead of the four stages
    uses: list[str] = field(default_factory=list)  # instruments that the script uses; the run locks them
    timeout_seconds: float = 3600  # of the whole script
    uses_hil: dict[str, list[str]] = field(default_factory=dict)  # instruments of a Test ID or group, used only in hil mode
    test_groups: dict[str, list[str]] = field(default_factory=dict)  # own names for several Test IDs
    variables: dict[str, str] = field(default_factory=dict)  # the folders and the search path of the tools, for the script
    kind: str = "pipeline"  # or "test": only tests of mcp/pytest, a single job that also uses the runner


@dataclass
class IssuesConfig:
    repository: str
    pipelines: list[str]  # the only ones that labels can start
    repeat: int
    most_repeats: int  # that a label repeat:<number> can ask for
    worktree: str
    publish_details: bool  # post error lines and the summary, not only the counts
    hil: bool  # whether an issue can start tests with real hardware


def config_path() -> Path:
    return Path(os.environ.get("LNXDEV_MCP_CONFIG", DEFAULT_PATH)).expanduser()


def _read_file(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolError(f"Cannot read configuration {path}: {exc}") from exc


def _read_config(server: bool = False) -> tuple[Path, dict]:
    """Return devices.toml together with server.toml from the same directory, which may be missing.

    The path is for messages: that of server.toml for its settings.
    """
    path = config_path()
    if not path.exists():
        raise ToolError(f"No configuration at {path}. See mcp/configs/devices.toml.")
    data = _read_file(path)
    settings = path.resolve().with_name("server.toml")
    if not settings.exists():
        return path, data
    other = _read_file(settings)
    if twice := data.keys() & other.keys():
        raise ToolError(f"{', '.join(sorted(twice))} is both in {path} and in {settings}.")
    return settings if server else path, data | other


def _read_equipment(devices: Path) -> dict[str, tuple[Path, dict]]:
    """Return the instruments and their files. There is one file for each kind, in the directory of devices.toml."""
    found: dict[str, tuple[Path, dict]] = {}
    for path in sorted(devices.resolve().parent.glob(EQUIPMENT_FILES)):
        data = _read_file(path)
        entries = data.get("equipment", {})
        if data.keys() - {"equipment"} or not isinstance(entries, dict) or not all(isinstance(e, dict) for e in entries.values()):
            raise ToolError(f"{path} can only have a table [equipment.<name>] for each instrument.")
        for name, entry in entries.items():
            if name in found:
                raise ToolError(f"{name} is both in {found[name][0]} and in {path}.")
            found[name] = path, entry
    return found


def _load_folders(path: Path, data: dict) -> dict[str, str]:
    """Return the paths in [folders]. Each one may use those above it."""
    entries = data.get("folders", {})
    if not isinstance(entries, dict):
        raise ToolError(f"[folders] in {path} must be a table.")
    folders: dict[str, str] = {}
    for name, value in entries.items():
        if not FOLDER.fullmatch(f"{{{name}}}") or name == "worktree":
            raise ToolError(f"Invalid name {name!r} in [folders] in {path}.")
        value = _expand(value, folders, f"{name} of [folders] in {path}")
        if not isinstance(value, str) or not Path(value).expanduser().is_absolute():
            raise ToolError(f"{name} of [folders] in {path} must be an absolute path.")
        folders[name] = value
    return folders


def _expand(value: object, folders: dict[str, str], where: str) -> object:
    """Replace {name} by the folder with this name. {worktree} stays, because each run replaces it."""

    def folder(match: re.Match) -> str:
        if match[1] == "worktree":
            return match[0]
        if match[1] not in folders:
            raise ToolError(f"{where} uses {match[0]}, which is not in [folders]. Known: {', '.join(folders) or 'none'}.")
        return folders[match[1]]

    return FOLDER.sub(folder, value) if isinstance(value, str) else value


def _expand_command(command: list[str], folders: dict[str, str]) -> list[str]:
    """Replace the names of folders in a command. Other text in braces stays, because it can be part of a script."""

    def folder(match: re.Match) -> str:
        return str(Path(folders[match[1]]).expanduser()) if match[1] in folders else match[0]

    return [FOLDER.sub(folder, item) for item in command]


def has_local_llm() -> bool:
    return "local_llm" in _read_config()[1]


def load_local_llm_config() -> LocalLlmConfig:
    path, data = _read_config(server=True)
    entry = data.get("local_llm")
    if not isinstance(entry, dict):
        raise ToolError(f"No [local_llm] table in {path}. See mcp/configs/server.toml.")
    defaults = {
        "url": "http://127.0.0.1:11434",
        "model": "",
        "context_tokens": 8192,
        "timeout_seconds": 300,
        "parallel_jobs": 1,
        "queue": "fifo",
        "queue_limit": 3,
        "think": False,
        "output_dir": "",
    }
    if unknown := entry.keys() - defaults.keys():
        raise ToolError(f"Unknown [local_llm] setting in {path}: {', '.join(sorted(unknown))}.")
    for name, default in defaults.items():
        if type(entry.get(name, default)) is not type(default):
            raise ToolError(f"{name} of [local_llm] in {path} must be of type {type(default).__name__}.")
    config = LocalLlmConfig(**{**defaults, **entry})
    config.output_dir = _expand(config.output_dir, _load_folders(path, data), f"output_dir of [local_llm] in {path}")
    config.url = config.url.rstrip("/")
    if config.queue not in ("fifo", "priority"):
        raise ToolError(f'queue of [local_llm] in {path} must be "fifo" or "priority".')
    if config.output_dir and not Path(config.output_dir).expanduser().is_absolute():
        raise ToolError(f"output_dir of [local_llm] in {path} must be an absolute path.")
    if not re.fullmatch(r"https?://[^\s/?#]+", config.url):
        raise ToolError(f"url of [local_llm] in {path} must look like http://127.0.0.1:11434.")
    if not config.model:
        raise ToolError(f"[local_llm] in {path} needs a model, such as qwen3.5:4b.")
    if config.context_tokens < 1024 or config.timeout_seconds < 1 or config.parallel_jobs < 1 or config.queue_limit < 1:
        raise ToolError(
            f"[local_llm] in {path} needs context_tokens >= 1024, timeout_seconds >= 1, parallel_jobs >= 1, "
            "and queue_limit >= 1."
        )
    return config


def load_result_dir() -> Path | None:
    """Return where pipelines keep their results, or None to delete them with the connection."""
    path, data = _read_config(server=True)
    if "artifacts_dir" in data:
        raise ToolError(f"artifacts_dir in {path} is now called result_dir.")
    return _directory("result_dir", path, data)


def _directory(key: str, path: Path, data: dict) -> Path | None:
    value = _expand(data.get(key), _load_folders(path, data), f"{key} in {path}")
    if value is None:
        return None
    if not isinstance(value, str) or not Path(value).expanduser().is_absolute():
        raise ToolError(f"{key} in {path} must be an absolute path.")
    return Path(value).expanduser()


def load_pipelines_dir() -> Path | None:
    """Return the folder with one folder for each pipeline."""
    return _directory("pipelines_dir", *_read_config())


def select_worktree(config: PipelineConfig, worktree: str | None) -> PipelineConfig:
    """Return the pipeline for one Git worktree."""
    template = str(config.directory)
    if "{worktree}" not in template:
        if worktree:
            raise ToolError(f"Pipeline {config.name} does not use a worktree.")
        return config
    if not worktree or not DEVICE_NAME.fullmatch(worktree):
        raise ToolError(f"Pipeline {config.name} needs the directory name of a worktree, such as project-main.")
    return replace(config, directory=Path(template.replace("{worktree}", worktree)))


def load_tools_dir() -> Path:
    """Return the folder for programs, mcp/tools."""
    folders = _load_folders(*_read_config())
    if "mcp" not in folders:
        raise ToolError(f"mcp is missing in [folders] of the configuration {config_path()}.")
    return Path(folders["mcp"]).expanduser() / "tools"


def load_github_toolsets() -> list[str]:
    """Return what agents may use of the GitHub MCP: issues, and pull requests only if [github] says so."""
    path, data = _read_config(server=True)
    entry = data.get("github", {})
    toolsets = entry.get("toolsets", ["issues"]) if isinstance(entry, dict) else None
    if not isinstance(toolsets, list) or not toolsets or entry.keys() - {"toolsets"}:
        raise ToolError(f'[github] in {path} must look like toolsets = ["issues"].')
    if wrong := [str(name) for name in toolsets if name not in GITHUB_TOOLSETS]:
        raise ToolError(f"toolsets of [github] in {path} can have {', '.join(GITHUB_TOOLSETS)}, not {', '.join(wrong)}.")
    return toolsets


def has_db_branch() -> bool:
    return "db_branch" in _read_config(server=True)[1]


def load_db_branch_config() -> DbBranchConfig:
    path, data = _read_config(server=True)
    entry = data.get("db_branch")
    if not isinstance(entry, dict):
        raise ToolError(f"No [db_branch] table in {path}. See mcp/configs/server.toml.")
    if unknown := entry.keys() - {"repository", "server", "site", "publish_details", "former_names"}:
        raise ToolError(f"Unknown [db_branch] setting in {path}: {', '.join(sorted(unknown))}.")
    config = DbBranchConfig(
        entry.get("repository", ""), entry.get("server", ""), entry.get("site", ""), entry.get("publish_details", False), entry.get("former_names", [])
    )
    if not isinstance(config.repository, str) or not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[\w.-]+", config.repository):
        raise ToolError(f"repository of [db_branch] in {path} must look like owner/name.")
    if not isinstance(config.server, str) or not re.fullmatch(r"[A-Za-z0-9][\w-]*", config.server):
        raise ToolError(f"server of [db_branch] in {path} must be a name of letters, digits, _ and -.")
    names = config.former_names
    if not isinstance(names, list) or not all(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][\w-]*", name) for name in names):
        raise ToolError(f'former_names of [db_branch] in {path} must be a list of names, such as ["server-a"].')
    if not isinstance(config.site, str) or not re.fullmatch(r"(https://[\w.-]+(/[\w.-]+)*/?)?", config.site):
        raise ToolError(f"site of [db_branch] in {path} must look like https://owner.github.io/name.")
    config.site = config.site.rstrip("/")
    if type(config.publish_details) is not bool:
        raise ToolError(f"publish_details of [db_branch] in {path} must be true or false.")
    return config


def load_issues_config() -> IssuesConfig:
    path, data = _read_config(server=True)
    entry = data.get("issues")
    if not isinstance(entry, dict):
        raise ToolError(f"No [issues] table in {path}. See mcp/configs/server.toml.")
    defaults = {"repository": "", "pipelines": [], "repeat": 10, "most_repeats": 100, "worktree": "", "publish_details": False, "hil": False}
    if unknown := entry.keys() - defaults.keys():
        raise ToolError(f"Unknown [issues] setting in {path}: {', '.join(sorted(unknown))}.")
    for name, default in defaults.items():
        if type(entry.get(name, default)) is not type(default):
            raise ToolError(f"{name} of [issues] in {path} must be of type {type(default).__name__}.")
    config = IssuesConfig(**{**defaults, **entry})
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[\w.-]+", config.repository):
        raise ToolError(f"repository of [issues] in {path} must look like owner/name.")
    if not 1 <= config.repeat <= 1000 or not 1 <= config.most_repeats <= 1000:
        raise ToolError(f"repeat and most_repeats of [issues] in {path} must be from 1 to 1000.")
    return config


def select_test(config: PipelineConfig, test_id: str | None, mode: str | None) -> PipelineConfig:
    """Give the script $TEST_ID and $FIXTURE_MODE, which it passes on to pytest."""
    if not test_id and not mode:
        return config
    wanted = config.test_groups.get(test_id, [test_id]) if test_id else []
    if wrong := [name for name in wanted if not TEST_ID.fullmatch(name)]:
        groups = f" or a group of {config.name}: {', '.join(config.test_groups)}" if config.test_groups else ""
        raise ToolError(f"{wrong[0]!r} is not a Test ID such as CT-UART-001 or CT-UART-*{groups}.")
    test_id = ",".join(wanted)
    chosen = {name: value for name, value in (("TEST_ID", test_id), ("FIXTURE_MODE", mode)) if value}
    if missing := [f"${name}" for name in chosen if name not in config.script]:
        raise ToolError(f"The script of {config.name} does not use {' and '.join(missing)}, so it always runs the same tests.")
    uses = config.uses
    if mode == "hil" and config.uses_hil:
        names = [names for name in wanted for key, names in config.uses_hil.items() if fnmatchcase(name, key)]
        if not wanted or not all(any(fnmatchcase(name, key) for key in config.uses_hil) for name in wanted):
            raise ToolError(f"{config.name} needs one of these Test IDs for hil: {', '.join(config.uses_hil)}.")
        uses = list(dict.fromkeys(uses + sum(names, [])))
        chosen["EQUIPMENTS"] = ",".join(uses)  # if there are several of a kind, the tests take the one that is locked
    return replace(config, uses=uses, variables={**config.variables, **chosen})


# A test job. In hil mode, the tests first run once in mock, so a test that is broken itself never reaches the hardware.
TEST_JOB = "board-test"
TEST_SCRIPT = """
pytest="$(dirname "$LDM_PYTHON")/lnxdev-pytest"
[ -x "$pytest" ] || pytest="$(dirname "$LDM_PYTHON")/pytest"  # when the server itself is developed
if [ "$FIXTURE_MODE" = hil ]; then
    step mock env -u RUN_DIR "$pytest" -q "$MCP_DIR/pytest/test_cases" --test-id "$TEST_ID" --fixture-mode mock
fi
step tests "$pytest" -q "$MCP_DIR/pytest/test_cases" --test-id "$TEST_ID" --fixture-mode "$FIXTURE_MODE"
"""


def tests_folder() -> Path:
    folders = _load_folders(*_read_config())
    if "mcp" not in folders:
        raise ToolError(f"mcp is missing in [folders] of the configuration {config_path()}.")
    return Path(folders["mcp"]).expanduser() / "pytest"


def _test_job() -> PipelineConfig:
    folder, folders = tests_folder(), _load_folders(*_read_config())
    file = folder / "tests.toml"
    entry = _read_file(file) if file.exists() else {}
    if unknown := entry.keys() - {"timeout_seconds", "uses_hil", "test_groups"}:
        raise ToolError(f"Unknown setting in {file}: {', '.join(sorted(unknown))}.")
    tools = [path for name in ("mcp", "programs") if name in folders
             and (path := Path(folders[name]).expanduser() / ("tools" if name == "mcp" else "")).is_dir()]  # fmt: skip
    entry = entry | {"directory": str(folder), "tools": [str(tool) for tool in tools]}
    return replace(_parse_pipeline(str(file), TEST_JOB, entry, folders, TEST_SCRIPT), kind="test")


def load_tests(test_id: str = "CT-*", mode: str = "mock") -> PipelineConfig:
    """Return the job for a test, a group such as CT-UART-*, or a group of tests.toml."""
    return select_test(_test_job(), test_id, mode)


def load_test_groups() -> dict[str, list[str]]:
    return _test_job().test_groups


def load_pipelines() -> tuple[dict[str, PipelineConfig], dict[str, str]]:
    """Return the pipelines, and why files in pipelines_dir cannot be used. A bad file does not stop the others."""
    path, data = _read_config()
    folders = _load_folders(path, data)
    pipelines = data.get("pipelines", {})
    if not isinstance(pipelines, dict):
        raise ToolError(f"Each pipeline in {path} must be a [pipelines.<name>] table.")
    good = {
        name: _parse_pipeline(f"[pipelines.{name}] in {path}", name, entry, folders) for name, entry in pipelines.items()
    }
    bad: dict[str, str] = {}
    if folder := _directory("pipelines_dir", path, data):
        common = _read_file(folder / COMMON) if (folder / COMMON).exists() else {}
        if unknown := common.keys() - COMMON_SETTINGS:
            raise ToolError(f"{folder / COMMON} cannot set {', '.join(sorted(unknown))} for all pipelines.")
        for file in sorted(set(folder.glob("*.toml")) - {folder / COMMON}):
            bad[file.stem] = f"Move {file} into a folder of its own: {file.stem}/{file.name}, with {file.stem}.sh."
        for own in sorted(folder.iterdir()):
            name = own.name
            if not own.is_dir() or name.startswith((".", "_")):
                continue
            file, script = own / f"{name}.toml", own / f"{name}.sh"
            try:
                if missing := [path.name for path in (file, script) if not path.is_file()]:
                    raise ToolError(f"{own} needs {' and '.join(missing)}: the folder and its files have the same name.")
                if name in pipelines:
                    good.pop(name)
                    raise ToolError(f"Pipeline {name} is defined twice: in {path} and in {file}.")
                entry = tomllib.loads(file.read_text(encoding="utf-8"))
                tools = [entry.get("tools", []), common.get("tools", [])]
                if not all(isinstance(value, list) for value in tools):
                    raise ToolError(f"tools of {file} must be a list of folders.")
                good[name] = _parse_pipeline(str(file), name, common | entry | {"tools": sum(tools, [])}, folders,
                                             script.read_text(encoding="utf-8"))  # fmt: skip
            except (OSError, ValueError) as exc:
                bad[name] = f"Cannot read {own}: {exc}"
            except ToolError as exc:
                bad[name] = str(exc)
    return good, bad


def has_one_step(config: PipelineConfig) -> bool:
    if config.script:
        lines = "\n".join(line for line in config.script.splitlines() if not line.lstrip().startswith("#"))
        calls = re.findall(r"(?:^|[;&|{(!]|\b(?:do|then|else|if))[ \t]*step[ \t]", lines, re.MULTILINE)
        return len(calls) == 1 and not re.search(r"\b(?:for|while|until)\b|\(\)", lines)  # these can repeat the step
    return sum(map(len, (config.build, config.deploy, config.test, config.check))) + bool(config.firmware) == 1


def load_pipeline(name: str, one_step: bool = False) -> PipelineConfig:
    """Return a pipeline. It connects at least two steps; only the Build MCP also takes one with a single build step."""
    good, bad = load_pipelines()
    if name in bad:
        raise ToolError(bad[name])
    if name not in good:
        raise ToolError(f"Unknown pipeline {name!r}. Known: {', '.join(good) or 'none'}.")
    if not one_step and has_one_step(good[name]):
        raise ToolError(
            f"{name} has only one step. A pipeline connects at least two, such as build and test. "
            "For one test, also repeated, use run_test or lnxdev-board-test; for one build, build_project."
        )
    return good[name]


def _parse_pipeline(
    where: str, name: str, entry: object, folders: dict[str, str], script: str | None = None
) -> PipelineConfig:
    if not DEVICE_NAME.fullmatch(name):
        raise ToolError(f"Invalid pipeline name in {where}.")
    if not isinstance(entry, dict):
        raise ToolError(f"{where} must be a table.")
    if script is not None and (steps := entry.keys() & set(STAGES)):
        raise ToolError(f"{where} has only settings. Write the steps of {', '.join(sorted(steps))} into {name}.sh.")
    own = STAGES if script is None else ("uses", "uses_hil", "test_groups", "timeout_seconds", "tools")
    if unknown := entry.keys() - {"directory", "device", "firmware", "report", *own}:
        raise ToolError(f"Unknown setting in {where}: {', '.join(sorted(unknown))}.")
    for key in ("directory", "device", "firmware"):
        if not isinstance(entry.get(key, ""), str):
            raise ToolError(f"{key} of {where} must be text.")
    for key in ("report", "uses", "tools"):
        value = entry.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ToolError(f"{key} of {where} must be a list of texts.")
    if wrong := set(entry.get("report", [])) - set(REPORTS):
        raise ToolError(f"report of {where} can have only {', '.join(REPORTS)}, not {', '.join(sorted(wrong))}.")
    directory = Path(_expand(entry.get("directory", ""), folders, f"directory of {where}")).expanduser()
    if not directory.is_absolute():
        raise ToolError(f"{where} needs a directory with an absolute path.")
    device, firmware = entry.get("device") or None, entry.get("firmware") or None
    if firmware and not device:
        raise ToolError(f"{where} needs a device to flash the firmware onto.")
    report = entry.get("report", [])
    if script is not None:
        timeout = entry.get("timeout_seconds", 3600)
        if type(timeout) not in (int, float) or not 0 < timeout <= 7 * 86400:
            raise ToolError(f"timeout_seconds of {where} must be a positive number.")
        tools = [Path(_expand(tool, folders, f"tools of {where}")).expanduser() for tool in entry.get("tools", [])]
        if missing := [str(tool) for tool in tools if not (tool.is_absolute() and tool.is_dir())]:
            raise ToolError(f"tools of {where}: there is no folder {', '.join(missing)}.")
        path = os.pathsep.join([*map(str, tools), os.environ.get("PATH", os.defpath)])
        variables = {
            f"{re.sub(r'[^A-Za-z0-9]', '_', key).upper()}_DIR": str(Path(value).expanduser())
            for key, value in folders.items()
        } | {"DEVICE": device or "", "FIRMWARE": firmware or "", "PATH": path}
        uses_hil = entry.get("uses_hil", {})
        if not isinstance(uses_hil, dict) or not all(
            TEST_ID.fullmatch(key) and isinstance(names, list) and all(isinstance(item, str) for item in names)
            for key, names in uses_hil.items()
        ):
            raise ToolError(f'uses_hil of {where} must look like {{ "CT-FTDI-*" = ["ft2232"] }}.')
        groups = entry.get("test_groups", {})
        if not isinstance(groups, dict) or not all(
            TEST_GROUP.fullmatch(key) and isinstance(ids, list) and ids
            and all(isinstance(item, str) and TEST_ID.fullmatch(item) for item in ids)
            for key, ids in groups.items()
        ):  # fmt: skip
            raise ToolError(f'test_groups of {where} must look like {{ smoke = ["CT-UART-001", "CT-USB-*"] }}, with small letters.')
        return PipelineConfig(
            name, directory, device, firmware, [], [], [], [], report, script, entry.get("uses", []), timeout,
            uses_hil, groups, variables,
        )  # fmt: skip

    stages: dict[str, list[PipelineStep]] = {}
    for stage in STAGES:
        steps = entry.get(stage, {})
        if not isinstance(steps, dict):
            raise ToolError(f"{stage} of {where} must be a table of steps.")
        stages[stage] = [_parse_step(f"{stage}.{key} of {where}", key, step) for key, step in steps.items()]
        for step in stages[stage]:
            step.command = _expand_command(step.command, folders)
        for step in stages[stage]:
            _check_step(f"{stage}.{step.name} of {where}", stage, step, device, firmware)
    if same := {step.name for step in stages["test"]} & {step.name for step in stages["check"]}:
        raise ToolError(f"test and check of {where} both have a step {min(same)}. Their logs need different names.")
    if any(step.uses for stage in ("build", "deploy") for step in stages[stage]):
        raise ToolError(f"{where} can set uses only in test and check.")
    if firmware and any(step.name == "flash" for step in stages["deploy"]):
        raise ToolError(f"deploy.flash of {where} is the built-in step that flashes the firmware. Use another name.")
    if not any(stages.values()) and not firmware:
        raise ToolError(f"{where} has no steps.")
    return PipelineConfig(name, directory, device, firmware, **stages, report=report)


def _check_step(where: str, stage: str, step: PipelineStep, device: str | None, firmware: str | None) -> None:
    if step.command:
        return
    if stage not in ("test", "check"):
        raise ToolError(f"{where} needs a command.")
    if not device:
        raise ToolError(f"{where} needs a device.")
    if step.gdb and not firmware:
        raise ToolError(f"{where} needs firmware for its symbols.")
    if stage == "check" and (step.send or step.power not in ("", "measure")):
        raise ToolError(f"{where} may only measure and read.")


def parse_script_step(config: PipelineConfig, stage: str, name: str, entry: dict) -> PipelineStep:
    """Check a step that the script of a pipeline asks for."""
    where = f"{stage}.{name} of {config.name}.sh"
    step = _parse_step(where, name, entry)
    _check_step(where, stage, step, config.device, config.firmware)
    return step


def pause_seconds(where: str, entry: dict) -> float:
    """Return how long the runner waits before a step."""
    seconds = entry.get("pause_seconds", 0)
    if type(seconds) not in (int, float) or not 0 <= seconds <= 86400:
        raise ToolError(f"pause_seconds of {where} must be a number of seconds from 0.")
    return seconds


def _is_limit(limit: object) -> bool:
    if not isinstance(limit, dict) or not limit or limit.keys() - {"min", "max"}:
        return False
    return all(type(number) in (int, float) for number in limit.values())


def _parse_step(where: str, name: str, entry: object) -> PipelineStep:
    if not DEVICE_NAME.fullmatch(name):
        raise ToolError(f"Invalid name of {where}.")
    if not isinstance(entry, dict):
        raise ToolError(f'{where} must be a table such as {{ command = ["make"] }}.')
    if unknown := entry.keys() - {field.name for field in fields(PipelineStep)} | entry.keys() & {"name"}:
        raise ToolError(f"Unknown setting in {where}: {', '.join(sorted(unknown))}.")
    for key in ("command", "gdb", "uart_command", "ssh_command", "uses"):
        value = entry.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ToolError(f'{key} of {where} must be a list of texts such as ["make", "all"].')
    for key in ("send", "expect", "power", "profiler"):
        if not isinstance(entry.get(key, ""), str):
            raise ToolError(f"{key} of {where} must be text.")
    for key in ("profile_seconds", "timeout_seconds", "off_seconds"):
        if type(entry.get(key, 1)) not in (int, float) or not 0 < entry.get(key, 1) <= 86400:
            raise ToolError(f"{key} of {where} must be a positive number.")
    pause_seconds(where, entry)
    kinds = [key for key in ("command", "uart_command", "ssh_command", "power", "gdb", "profile_seconds") if entry.get(key)]
    if len(kinds) > 1 or not (kinds or entry.get("expect")):
        raise ToolError(f"{where} needs one of command, uart_command, ssh_command, power, gdb, profile_seconds, or expect.")
    kind = kinds[0] if kinds else ""
    if entry.get("send") and kind or entry.get("expect") and kind in ("command", "profile_seconds"):
        raise ToolError(f"{where} cannot combine {kind} with send or expect.")
    if kind == "uart_command" and any(ord(char) < 32 or ord(char) == 127 for item in entry[kind] for char in item):
        raise ToolError(f"uart_command of {where} must not contain line breaks or control characters.")
    if kind == "uart_command" and len(shlex.join(entry[kind]).encode()) > 900:
        raise ToolError(f"uart_command of {where} is too long for a console.")
    if kind == "power":
        if entry["power"] not in POWER:
            raise ToolError(f"power of {where} must be one of {', '.join(POWER)}.")
        if entry.get("expect") and entry["power"] not in ("cycle", "on"):
            raise ToolError(f"{where} can combine expect only with power that is switched on.")
    if "off_seconds" in entry and entry.get("power") != "cycle":
        raise ToolError(f'off_seconds of {where} needs power = "cycle".')
    if entry.get("uses") and kind != "command":
        raise ToolError(f"uses of {where} needs a command.")
    if entry.get("profiler") and (kind != "command" or entry["profiler"] not in PROFILERS):
        raise ToolError(f"profiler of {where} needs a command and must be one of {', '.join(PROFILERS)}.")
    values = entry.get("values", {})
    if values and (kind not in ("command", "uart_command", "ssh_command", "power") or entry.get("power") == "off"):
        raise ToolError(f"values of {where} needs a command, uart_command, ssh_command, or power that is measured.")
    if not isinstance(values, dict) or not all(_is_limit(limit) for limit in values.values()):
        raise ToolError(f"values of {where} must look like {{ MemAvailable = {{ min = 100000 }} }}, with min, max, or both.")
    return PipelineStep(
        name=name,
        command=entry.get("command", []),
        gdb=entry.get("gdb", []),
        profile_seconds=entry.get("profile_seconds", 0),
        send=entry.get("send", ""),
        expect=entry.get("expect", ""),
        timeout_seconds=entry.get("timeout_seconds", {"command": 600, "ssh_command": 60}.get(kind, 10)),
        uart_command=entry.get("uart_command", []),
        ssh_command=entry.get("ssh_command", []),
        power=entry.get("power", ""),
        off_seconds=entry.get("off_seconds", 2),
        values=values,
        uses=entry.get("uses", []),
        profiler=entry.get("profiler", ""),
        pause_seconds=pause_seconds(where, entry),
    )


def _parse_power(where: str, entry: dict, devices: dict) -> PowerConfig | None:
    power = entry.get("power")
    if power is None:
        return None
    if entry.get("target"):
        raise ToolError(f"{where}: a virtual board has no power supply.")
    if not isinstance(power, dict) or power.keys() - {"supply", "channel", "max_current"}:
        raise ToolError(f'{where} must look like {{ supply = "psu-1", channel = 1, max_current = 0.5 }}.')
    supply, channel, limit = power.get("supply"), power.get("channel"), power.get("max_current")
    if not isinstance(supply, str) or not devices.get(supply, {}).get("scpi"):
        raise ToolError(f"{where} needs a supply, which is the name of a device with scpi.")
    if channel is not None and (type(channel) is not int or not 1 <= channel <= 99):
        raise ToolError(f"channel of {where} must be a number from 1.")
    if type(limit) not in (int, float) or not 0 < limit < 1000:
        raise ToolError(f"{where} needs max_current in ampere. It protects the board from a short circuit.")
    return PowerConfig(supply, channel, limit)


def _openocd_file(name: str | None, path: Path, data: dict) -> str | None:
    """Return the path of an OpenOCD configuration. A name alone is in mcp/configs."""
    if name is None:
        return None
    folders = _load_folders(path, data)
    file = Path(_expand(name, folders, f"openocd in {path}")).expanduser()
    if file.is_absolute():
        return str(file)
    if "mcp" not in folders:
        raise ToolError(f"openocd in {path} needs an absolute path, because mcp is missing in [folders].")
    return str(Path(folders["mcp"]).expanduser() / "configs" / file)


def _is_levels(levels: object) -> bool:
    return isinstance(levels, list) and bool(levels) and all(type(level) is int and level in (0, 1) for level in levels)


def _check_bench(where: str, entry: dict, equipment: bool) -> None:
    """Check what the tests CT-BENCH-* use: limits of a board, a query of an instrument, and the settings of a Saleae."""
    limits = entry.get("limits", {})
    if not isinstance(limits, dict) or not all(_is_limit(limit) for limit in limits.values()):
        raise ToolError(f"limits of {where} must look like {{ voltage = {{ min = 3.2, max = 3.4 }} }}, with min, max, or both.")
    if limits and equipment:
        raise ToolError(f"limits of {where} is only for boards.")
    drive = entry.get("drive", {})
    if not isinstance(drive, dict) or not all(re.fullmatch(r"DIO([0-9]|1[0-5])", pin) and _is_levels(levels) for pin, levels in drive.items()):
        raise ToolError(f"drive of {where} must look like {{ DIO0 = [0, 1] }}, with DIO0 to DIO15 and the levels 0 and 1.")
    if drive and equipment:
        raise ToolError(f"drive of {where} is only for boards.")
    if "query" in entry and (not isinstance(entry["query"], str) or not re.fullmatch(r"[ -~]*\?[ -~]*", entry["query"]) or "scpi" not in entry):
        raise ToolError(f'query of {where} needs scpi, and must be a question such as "MEAS:VOLT:DC?".')
    if "logic2" in entry and not GDB_ADDRESS.fullmatch(str(entry["logic2"])):
        raise ToolError(f"logic2 of {where} must look like 127.0.0.1:10430.")
    for key in ("sample_rate", "analog_sample_rate"):
        if type(entry.get(key, 1)) is not int or entry.get(key, 1) < 1:
            raise ToolError(f"{key} of {where} must be a whole number of samples in a second.")
    if type(entry.get("capture_seconds", 1)) not in (int, float) or not 0 < entry.get("capture_seconds", 1) <= 600:
        raise ToolError(f"capture_seconds of {where} must be from 0 to 600.")


def load_config() -> DeviceConfig:
    path, data = _read_config()
    devices = data.get("devices", {})
    if not isinstance(devices, dict) or not all(isinstance(entry, dict) for entry in devices.values()):
        raise ToolError(f"Each device in {path} must be a [devices.<name>] table.")
    main_path, equipment = path, _read_equipment(path)
    if twice := devices.keys() & equipment.keys():
        name = min(twice)
        raise ToolError(f"{name} is both in {path} and in {equipment[name][0]}.")
    devices = devices | {name: entry for name, (_, entry) in equipment.items()}
    for name, entry in devices.items():
        path = equipment[name][0] if name in equipment else main_path
        if name in equipment and (board := entry.keys() & {"target", "serial", "gdb", "openocd", "power", "ssh"}):
            raise ToolError(f"{name} in {path} has {', '.join(sorted(board))}, which is for a board. Boards are in {main_path}.")
        # The name becomes a file name in lock_dir.
        if not DEVICE_NAME.fullmatch(name):
            raise ToolError(f"Invalid device name {name!r} in {path}.")
        if entry.get("target") not in (None, *TARGETS):
            raise ToolError(f"Unknown target for {name} in {path}. Supported: {', '.join(TARGETS)}.")
        if entry.get("target") and ("serial" in entry or "gdb" in entry):
            raise ToolError(f"{name} in {path} is a virtual board, which has its own serial and gdb connection.")
        if "openocd" in entry:
            if entry.keys() & {"target", "gdb"}:
                raise ToolError(f"{name} in {path} has openocd, which already gives it flash, reset, and GDB. Remove target and gdb.")
            if not isinstance(entry["openocd"], str) or not re.fullmatch(r"[\w./{}+ -]+\.cfg", entry["openocd"]):
                raise ToolError(f"openocd of {name} in {path} must be a file such as board-a.cfg.")
        if not str(entry.get("serial", "/")).startswith("/"):
            raise ToolError(f"serial of {name} in {path} must be an absolute path such as /dev/ttyUSB0.")
        if type(entry.get("baudrate", 1)) is not int:
            raise ToolError(f"baudrate of {name} in {path} must be a number.")
        if "gdb" in entry and not GDB_ADDRESS.fullmatch(str(entry["gdb"])):
            raise ToolError(f"gdb of {name} in {path} must look like localhost:3333.")
        if "ssh" in entry and not SSH_HOST.fullmatch(str(entry["ssh"])):
            raise ToolError(f"ssh of {name} in {path} must look like root@board.example.")
        if "usb_id" in entry and not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", str(entry["usb_id"])):
            raise ToolError(f'usb_id of {name} in {path} must look like "0403:6010", in small letters as lsusb shows it.')
        if "serial_number" in entry and (not isinstance(entry["serial_number"], str) or "usb_id" not in entry):
            raise ToolError(f"serial_number of {name} in {path} must be text in quotes and needs a usb_id.")
        if type(entry.get("allow_outputs", False)) is not bool:
            raise ToolError(f"allow_outputs of {name} in {path} must be true or false.")
        _check_bench(f"{name} in {path}", entry, name in equipment)
        used = entry.get("equipments", [])
        if not isinstance(used, list) or not all(isinstance(other, str) for other in used):
            raise ToolError(f'equipments of {name} in {path} must be a list of names such as ["ft2232"].')
        if used and name in equipment:
            raise ToolError(f"equipments of {name} in {path} is only for boards.")
        if unknown := [other for other in used if other not in equipment]:
            raise ToolError(f"equipments of {name} in {path} has {unknown[0]}, which is in no {EQUIPMENT_FILES}.")
        channels = entry.get("channels", {})
        if not isinstance(channels, dict) or not all(isinstance(value, list) for value in channels.values()):
            raise ToolError(f'channels of {name} in {path} must look like {{ A = ["jtag"], B = ["uart"] }}.')
        pins = entry.get("input_only_pins", {})
        if not isinstance(pins, dict) or not all(isinstance(reason, str) for reason in pins.values()):
            raise ToolError(f'input_only_pins of {name} in {path} must look like {{ ADBUS2 = "why" }}.')
        if "scpi" in entry:
            if entry.keys() & {"target", "serial", "gdb", "power", "ssh"}:
                raise ToolError(f"{name} in {path} is an instrument with scpi, so it cannot also be a board.")
            if not re.fullmatch(r"/\S+|[A-Za-z0-9.-]+:[0-9]{1,5}", str(entry["scpi"])):
                raise ToolError(f"scpi of {name} in {path} must look like psu.example:5025 or /dev/ttyUSB1.")
        if "digilent" in entry:
            if entry.keys() & {"target", "serial", "gdb", "power", "ssh", "scpi"}:
                raise ToolError(f"{name} in {path} is a Digilent device, so it cannot have another connection.")
            if not isinstance(entry["digilent"], str) or not re.fullmatch(r"[A-Za-z0-9]+", entry["digilent"]):
                raise ToolError(f'digilent of {name} in {path} must be "auto" or a serial number in quotes.')
    path = main_path
    power = {name: _parse_power(f"power of {name} in {path}", entry, devices) for name, entry in devices.items()}

    return DeviceConfig(
        lock_dir=_directory("lock_dir", path, data) or DEFAULT_LOCK_DIR.expanduser(),
        devices={
            name: DeviceEntry(
                description=str(entry.get("description", "")),
                target=entry.get("target"),
                serial=entry.get("serial"),
                baudrate=entry.get("baudrate", 115200),
                gdb=entry.get("gdb"),
                openocd=_openocd_file(entry.get("openocd"), main_path, data),
                scpi=entry.get("scpi"),
                ssh=entry.get("ssh"),
                digilent=entry.get("digilent"),
                usb_id=entry.get("usb_id"),
                serial_number=entry.get("serial_number"),
                board=str(entry.get("board", "")),
                equipments=entry.get("equipments", []),
                query=entry.get("query", ""),
                logic2=entry.get("logic2"),
                sample_rate=entry.get("sample_rate", 10_000_000),
                analog_sample_rate=entry.get("analog_sample_rate", 625_000),
                capture_seconds=entry.get("capture_seconds", 1.0),
                limits=entry.get("limits", {}),
                drive=entry.get("drive", {}),
                allow_outputs=entry.get("allow_outputs", False),
                channels=entry.get("channels", {}),
                input_only_pins=entry.get("input_only_pins", {}),
                power=power[name],
            )
            for name, entry in devices.items()
        },
    )

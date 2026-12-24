"""Device, pipeline, and local LLM configuration. It is read again for every tool call."""

import os
import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_PATH = Path("~/.config/linux-dev-mcp/devices.toml")
TARGETS = ("qemu-mps2-an385",)
GDB_ADDRESS = re.compile(r"[A-Za-z0-9.-]+:[0-9]{1,5}")  # GDB would run "| command" as a program
DEVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@dataclass
class DeviceEntry:
    description: str
    target: str | None  # how to flash and reset the device, or None if that is not supported
    serial: str | None  # path of the serial port
    baudrate: int
    gdb: str | None  # host:port of a GDB server such as OpenOCD


@dataclass
class DeviceConfig:
    lock_dir: Path
    devices: dict[str, DeviceEntry]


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
    """Runs a command, or else tests the device: GDB, profiling, or text on its UART."""

    name: str
    command: list[str]
    gdb: list[str]
    profile_seconds: float
    send: str
    expect: str
    timeout_seconds: float


@dataclass
class PipelineConfig:
    name: str
    directory: Path  # {worktree} in it is replaced for each run
    device: str | None
    firmware: str | None  # flashed after the deploy steps
    build: list[PipelineStep]
    deploy: list[PipelineStep]
    test: list[PipelineStep]


@dataclass
class IssuesConfig:
    repository: str
    pipelines: list[str]  # the only ones that labels can start
    repeat: int
    worktree: str
    publish_details: bool  # post error lines and the summary, not only the counts


def _read_config() -> tuple[Path, dict]:
    path = Path(os.environ.get("LINUX_DEV_MCP_CONFIG", DEFAULT_PATH)).expanduser()
    try:
        return path, tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ToolError(f"No configuration at {path}. See configs/devices.example.toml.") from None
    except (OSError, ValueError) as exc:
        raise ToolError(f"Cannot read configuration {path}: {exc}") from exc


def load_local_llm_config() -> LocalLlmConfig:
    path, data = _read_config()
    entry = data.get("local_llm")
    if not isinstance(entry, dict):
        raise ToolError(f"No [local_llm] table in {path}. See configs/devices.example.toml.")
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
    config.url = config.url.rstrip("/")
    if config.queue not in ("fifo", "priority"):
        raise ToolError(f'queue of [local_llm] in {path} must be "fifo" or "priority".')
    if config.output_dir and not Path(config.output_dir).expanduser().is_absolute():
        raise ToolError(f"output_dir of [local_llm] in {path} must be an absolute path.")
    if not re.fullmatch(r"https?://[^\s/?#]+", config.url):
        raise ToolError(f"url of [local_llm] in {path} must look like http://127.0.0.1:11434.")
    if not config.model:
        raise ToolError(f"[local_llm] in {path} needs a model, such as deepseek-r1:7b.")
    if config.context_tokens < 1024 or config.timeout_seconds < 1 or config.parallel_jobs < 1 or config.queue_limit < 1:
        raise ToolError(
            f"[local_llm] in {path} needs context_tokens >= 1024, timeout_seconds >= 1, parallel_jobs >= 1, "
            "and queue_limit >= 1."
        )
    return config


def load_artifacts_dir() -> Path | None:
    """Return where pipelines keep their results, or None to delete them with the connection."""
    path, data = _read_config()
    value = data.get("artifacts_dir")
    if value is None:
        return None
    if not isinstance(value, str) or not Path(value).expanduser().is_absolute():
        raise ToolError(f"artifacts_dir in {path} must be an absolute path.")
    return Path(value).expanduser()


def select_worktree(config: PipelineConfig, worktree: str | None) -> PipelineConfig:
    """Return the pipeline for one Git worktree."""
    template = str(config.directory)
    if "{worktree}" not in template:
        if worktree:
            raise ToolError(f"Pipeline {config.name} does not use a worktree.")
        return config
    if not worktree or not DEVICE_NAME.fullmatch(worktree):
        raise ToolError(f"Pipeline {config.name} needs the directory name of a worktree, such as project-claude.")
    return replace(config, directory=Path(template.replace("{worktree}", worktree)))


def load_issues_config() -> IssuesConfig:
    path, data = _read_config()
    entry = data.get("issues")
    if not isinstance(entry, dict):
        raise ToolError(f"No [issues] table in {path}. See configs/devices.example.toml.")
    defaults = {"repository": "", "pipelines": [], "repeat": 10, "worktree": "", "publish_details": False}
    if unknown := entry.keys() - defaults.keys():
        raise ToolError(f"Unknown [issues] setting in {path}: {', '.join(sorted(unknown))}.")
    for name, default in defaults.items():
        if type(entry.get(name, default)) is not type(default):
            raise ToolError(f"{name} of [issues] in {path} must be of type {type(default).__name__}.")
    config = IssuesConfig(**{**defaults, **entry})
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[\w.-]+", config.repository):
        raise ToolError(f"repository of [issues] in {path} must look like owner/name.")
    if not 1 <= config.repeat <= 1000:
        raise ToolError(f"repeat of [issues] in {path} must be from 1 to 1000.")
    return config


def load_pipelines() -> dict[str, PipelineConfig]:
    path, data = _read_config()
    pipelines = data.get("pipelines", {})
    if not isinstance(pipelines, dict):
        raise ToolError(f"Each pipeline in {path} must be a [pipelines.<name>] table.")
    return {name: _parse_pipeline(f"[pipelines.{name}] in {path}", name, entry) for name, entry in pipelines.items()}


def _parse_pipeline(where: str, name: str, entry: object) -> PipelineConfig:
    if not DEVICE_NAME.fullmatch(name):
        raise ToolError(f"Invalid pipeline name in {where}.")
    if not isinstance(entry, dict):
        raise ToolError(f"{where} must be a table.")
    if unknown := entry.keys() - {"directory", "device", "firmware", "build", "deploy", "test"}:
        raise ToolError(f"Unknown setting in {where}: {', '.join(sorted(unknown))}.")
    for key in ("directory", "device", "firmware"):
        if not isinstance(entry.get(key, ""), str):
            raise ToolError(f"{key} of {where} must be text.")
    directory = Path(entry.get("directory", "")).expanduser()
    if not directory.is_absolute():
        raise ToolError(f"{where} needs a directory with an absolute path.")
    device, firmware = entry.get("device") or None, entry.get("firmware") or None
    if firmware and not device:
        raise ToolError(f"{where} needs a device to flash the firmware onto.")

    stages: dict[str, list[PipelineStep]] = {}
    for stage in ("build", "deploy", "test"):
        steps = entry.get(stage, {})
        if not isinstance(steps, dict):
            raise ToolError(f"{stage} of {where} must be a table of steps.")
        stages[stage] = [_parse_step(f"{stage}.{key} of {where}", key, step) for key, step in steps.items()]
        for step in stages[stage]:
            if step.command:
                continue
            if stage != "test":
                raise ToolError(f"{stage}.{step.name} of {where} needs a command.")
            if not device:
                raise ToolError(f"{stage}.{step.name} of {where} needs a device.")
            if step.gdb and not firmware:
                raise ToolError(f"{stage}.{step.name} of {where} needs firmware for its symbols.")
    if firmware and any(step.name == "flash" for step in stages["deploy"]):
        raise ToolError(f"deploy.flash of {where} is the built-in step that flashes the firmware. Use another name.")
    if not any(stages.values()) and not firmware:
        raise ToolError(f"{where} has no steps.")
    return PipelineConfig(name, directory, device, firmware, **stages)


def _parse_step(where: str, name: str, entry: object) -> PipelineStep:
    if not DEVICE_NAME.fullmatch(name):
        raise ToolError(f"Invalid name of {where}.")
    if not isinstance(entry, dict):
        raise ToolError(f'{where} must be a table such as {{ command = ["make"] }}.')
    if unknown := entry.keys() - {"command", "gdb", "profile_seconds", "send", "expect", "timeout_seconds"}:
        raise ToolError(f"Unknown setting in {where}: {', '.join(sorted(unknown))}.")
    for key in ("command", "gdb"):
        value = entry.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ToolError(f'{key} of {where} must be a list of texts such as ["make", "all"].')
    for key in ("send", "expect"):
        if not isinstance(entry.get(key, ""), str):
            raise ToolError(f"{key} of {where} must be text.")
    for key in ("profile_seconds", "timeout_seconds"):
        if type(entry.get(key, 1)) not in (int, float) or not 0 < entry.get(key, 1) <= 86400:
            raise ToolError(f"{key} of {where} must be a positive number.")
    kinds = [key for key in ("command", "gdb", "profile_seconds") if entry.get(key)]
    if len(kinds) > 1 or not (kinds or entry.get("expect")):
        raise ToolError(f"{where} needs one of command, gdb, profile_seconds, or expect.")
    if entry.get("send") and kinds or entry.get("expect") and kinds not in ([], ["gdb"]):
        raise ToolError(f"{where} cannot combine {kinds[0]} with send or expect.")
    return PipelineStep(
        name=name,
        command=entry.get("command", []),
        gdb=entry.get("gdb", []),
        profile_seconds=entry.get("profile_seconds", 0),
        send=entry.get("send", ""),
        expect=entry.get("expect", ""),
        timeout_seconds=entry.get("timeout_seconds", 600 if entry.get("command") else 10),
    )


def load_config() -> DeviceConfig:
    path, data = _read_config()
    devices = data.get("devices", {})
    if not isinstance(devices, dict) or not all(isinstance(entry, dict) for entry in devices.values()):
        raise ToolError(f"Each device in {path} must be a [devices.<name>] table.")
    for name, entry in devices.items():
        # The name becomes a file name in lock_dir.
        if not DEVICE_NAME.fullmatch(name):
            raise ToolError(f"Invalid device name {name!r} in {path}.")
        if entry.get("target") not in (None, *TARGETS):
            raise ToolError(f"Unknown target for {name} in {path}. Supported: {', '.join(TARGETS)}.")
        if entry.get("target") and ("serial" in entry or "gdb" in entry):
            raise ToolError(f"{name} in {path} is a virtual board, which has its own serial and gdb connection.")
        if not str(entry.get("serial", "/")).startswith("/"):
            raise ToolError(f"serial of {name} in {path} must be an absolute path such as /dev/ttyUSB0.")
        if type(entry.get("baudrate", 1)) is not int:
            raise ToolError(f"baudrate of {name} in {path} must be a number.")
        if "gdb" in entry and not GDB_ADDRESS.fullmatch(str(entry["gdb"])):
            raise ToolError(f"gdb of {name} in {path} must look like localhost:3333.")

    return DeviceConfig(
        lock_dir=Path(str(data.get("lock_dir", "/tmp"))).expanduser(),
        devices={
            name: DeviceEntry(
                description=str(entry.get("description", "")),
                target=entry.get("target"),
                serial=entry.get("serial"),
                baudrate=entry.get("baudrate", 115200),
                gdb=entry.get("gdb"),
            )
            for name, entry in devices.items()
        },
    )

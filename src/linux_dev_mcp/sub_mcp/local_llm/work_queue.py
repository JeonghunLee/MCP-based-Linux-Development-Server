"""The jobs of the local LLM, shared by all agents of one Linux account.

Every job keeps who asked, when, what, and each result with its time. Each agent connection has its own server
process, so the records are files: one per open job, and a history of the finished ones. What a job asks the model
goes through the request and response queue of the Main MCP.
"""

import fcntl
import json
import os
import stat
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import LocalLlmConfig, load_config, load_result_dir
from linux_dev_mcp.main_mcp.locks import main_client
from linux_dev_mcp.main_mcp.main_mcp import MESSAGE_LIMIT, process_start

Priority = Literal["high", "normal", "low"]
HISTORY_LIMIT = 200
RESULT_LIMIT = 4000
RESULTS_LIMIT = 60


@dataclass
class JobResult:
    name: str
    text: str  # as it was returned, at most 4000 characters
    time: str


@dataclass
class JobRecord:
    id: str
    who: str
    what: str
    priority: Priority
    requested_at: str
    started_at: str | None
    finished_at: str | None
    status: Literal["waiting", "running", "finished", "failed", "interrupted"]
    results: list[JobResult]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _local(timestamp: str | None) -> str:
    return datetime.fromisoformat(timestamp).astimezone().strftime("%Y-%m-%d %H:%M:%S %z") if timestamp else "-"


def _indent(text: str) -> str:
    return "\n".join(f"      {line}".rstrip() for line in text.splitlines())


def format_report(record: JobRecord) -> str:
    """Write who asked, when, what, and every result with its time."""
    lines = [
        f"A. AI Agent: {record.who}",
        f"B. Date and Time: {_local(record.started_at or record.requested_at)}",
        "C. Request",
        f"   1. Request: {record.what}",
        f"   1. Request Time: {_local(record.requested_at)}",
        f"D. Result ({record.status})",
    ]
    for number, result in enumerate(record.results, start=1):
        lines += [f"   {number}. Result: {result.name}", _indent(result.text)]
        lines += [f"   {number}. Result Time: {_local(result.time)}"]
    return "\n".join(line for line in lines if line) + "\n"


class Queue:
    def __init__(self) -> None:
        parent = load_config().lock_dir / "sub_mcp"
        try:
            parent.mkdir(parents=True, exist_ok=True)
            # The account of the Main MCP has the plain name; others that share lock_dir have their own folder.
            directory = parent / ("local-llm" if parent.stat().st_uid == os.getuid() else f"local-llm-{os.getuid()}")
            directory.mkdir(mode=0o700, exist_ok=True)
            info = directory.lstat()
        except OSError as exc:
            raise ToolError(f"Cannot use the queue directory in {parent}: {exc.strerror}") from None
        # lock_dir may be /tmp, where someone else could have created it.
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ToolError(f"The queue directory {directory} belongs to another account.")
        self._directory = directory
        self._history = directory / "history.jsonl"

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with (self._directory / "queue.lock").open("w") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            yield

    def _write(self, data: dict) -> None:
        path = self._directory / f"{data['id']}.json"
        path.with_suffix(".tmp").write_text(json.dumps(data), encoding="utf-8")
        path.with_suffix(".tmp").replace(path)

    def _finish(self, data: dict, status: str) -> None:
        data |= {"status": status, "finished_at": _now()}
        lines = self._history.read_text(encoding="utf-8").splitlines() if self._history.exists() else []
        lines = [*lines[-HISTORY_LIMIT + 1 :], json.dumps(data)]
        temporary = self._history.with_suffix(".tmp")
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        temporary.replace(self._history)
        (self._directory / f"{data['id']}.json").unlink(missing_ok=True)

    def _open_jobs(self) -> list[dict]:
        """Return the open jobs. Jobs of a server that has exited move to the history."""
        jobs = []
        for path in self._directory.glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if process_start(data["pid"]) == data["process_start"]:
                jobs.append(data)
            else:
                data["results"].append(_result("Interrupted", "The agent disconnected before the job was finished."))
                self._finish(data, "interrupted")
        return jobs

    def records(self, limit: int) -> list[JobRecord]:
        """Return the open jobs in the order of their request, then the latest finished ones."""
        with self._locked():
            jobs = sorted(self._open_jobs(), key=lambda data: data["requested"])
            lines = self._history.read_text(encoding="utf-8").splitlines() if self._history.exists() else []
        finished = [json.loads(line) for line in reversed(lines)]
        return [_record(data) for data in [*jobs, *finished][:limit]]

    def find(self, job_id: str) -> JobRecord:
        for record in self.records(HISTORY_LIMIT + 1000):
            if record.id == job_id:
                return record
        raise ToolError(f"No local LLM job with the id {job_id!r}. Use get_local_llm_jobs to list them.")


def waiting_requests() -> int:
    return main_client().request("waiting")["waiting"]


def _result(name: str, text: str) -> dict:
    if len(text) > RESULT_LIMIT:
        text = f"[start cut off]\n{text[-RESULT_LIMIT:]}"
    return asdict(JobResult(name, text, _now()))


def _record(data: dict) -> JobRecord:
    fields = {name: data[name] for name in JobRecord.__dataclass_fields__}
    return JobRecord(**fields | {"results": [JobResult(**result) for result in data["results"]]})


class Ticket:
    """One job, with its place in the request queue."""

    def __init__(self, config: LocalLlmConfig, who: str, what: str, priority: Priority, waits: bool = True) -> None:
        """waits is False for a job that starts with other work and asks the model later."""
        self._queue = Queue()
        self._config = config
        now = _now()
        self._data = {
            **asdict(JobRecord(uuid.uuid4().hex[:12], who, what, priority, now, None, None, "waiting", [])),
            "requested": time.time_ns(),
            "pid": os.getpid(),
            "process_start": process_start(os.getpid()),
        }
        if not waits:
            self._data |= {"status": "running", "started_at": now}
        self._place = uuid.uuid4().hex if waits else ""
        if waits:
            answer = main_client().request("submit", request=self._request(self._place, None, config.queue_limit))
            if not answer["ok"]:
                raise ToolError(f"The local LLM is busy: {answer['waiting']} jobs are waiting. Do this task yourself.")
        with self._queue._locked():
            self._queue._write(self._data)

    @property
    def record(self) -> JobRecord:
        return _record(self._data)

    def _request(self, request_id: str, body: dict | None, limit: int | None) -> dict:
        return {
            "id": request_id,
            "priority": self._data["priority"],
            "requested": self._data["requested"],
            "body": body,
            "limit": limit,
            "by_priority": self._config.queue == "priority",
            "parallel": self._config.parallel_jobs,
        }

    def ask(self, body: dict) -> dict:
        """Send a request to the local LLM and wait for the response."""
        request_id, self._place = self._place or uuid.uuid4().hex, ""
        request = self._request(request_id, body, None)
        if len(json.dumps(request)) > MESSAGE_LIMIT - 1000:
            raise ToolError("The input is too long for the local LLM. Extract the relevant lines first.")
        client = main_client()
        client.request("submit", request=request)
        try:
            while True:
                answer = client.request("response", id=request_id)
                if answer["state"] in ("running", "answered") and self._data["started_at"] is None:
                    self._update(status="running", started_at=_now())
                if answer["state"] == "answered":
                    return answer["response"]
                if answer["state"] == "unknown":  # the Main MCP was started again
                    client.request("submit", request=request)
                time.sleep(0.1)
        finally:
            self._forget(request_id)

    def _forget(self, request_id: str) -> None:
        with suppress(ToolError):
            main_client().request("forget", id=request_id)

    def _update(self, **changes: object) -> None:
        with self._queue._locked():
            self._data |= changes
            self._queue._write(self._data)

    def add(self, name: str, text: str) -> None:
        """Record one result with the time now."""
        if len(self._data["results"]) < RESULTS_LIMIT:
            self._update(results=[*self._data["results"], _result(name, text)])

    def finish(self, error: str = "") -> None:
        if self._place:  # it ended without asking the model
            self._forget(self._place)
        if error:
            self.add("Error", error)
        with self._queue._locked():
            self._queue._open_jobs()  # first record what was interrupted earlier
            self._queue._finish(self._data, "failed" if error else "finished")
        try:
            if results := load_result_dir():
                folder = results / "reports"
                folder.mkdir(parents=True, exist_ok=True)
                name = f"{datetime.now():%Y%m%d-%H%M%S}-local-llm-{self._data['id']}.txt"
                (folder / name).write_text(format_report(self.record), encoding="utf-8")
        except (OSError, ToolError):
            pass  # the history still has the record


@contextmanager
def ticket(config: LocalLlmConfig, who: str, what: str, priority: Priority = "normal") -> Iterator[Ticket]:
    """Record a job of a command line program. The program adds the results."""
    job = Ticket(config, who, what, priority, waits=False)
    try:
        yield job
    except BaseException as exc:
        job.finish(str(exc) or type(exc).__name__)
        raise
    job.finish()

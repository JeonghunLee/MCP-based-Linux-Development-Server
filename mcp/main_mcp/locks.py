"""Exclusive use of devices, registered with the Main MCP.

Each agent connection runs its own server process. The Main MCP gives a device to one process at a time and
releases it when that process ends. Within this process, LockManager knows which agent or job holds it.
"""

import contextlib
import json
import os
import socket
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import load_config
from main_mcp.main_mcp import SOCKET, Claim

CONNECT_SECONDS = 10  # a restart by the watchdog takes less
ANSWER_SECONDS = 10
CHECK_SECONDS = 0.5
TURN_SECONDS = 600  # a repeated test lets others go first between two runs, and waits this long for its next turn


class DeviceBusy(ToolError):
    """Someone else is using the device."""


_place: ContextVar[dict | None] = ContextVar("place", default=None)  # in the waiting line, of the job in this thread


def when_free[T](
    action: Callable[[], T],
    wait_seconds: float,
    tell: Callable[[str], None] = lambda text: print(text, file=sys.stderr, flush=True),
    stopped: Callable[[], bool] = lambda: False,
) -> T:
    """Do an action that needs devices. While one of them is in use, wait in the line of the Main MCP and try again."""
    if wait_seconds <= 0:
        return action()
    place, deadline, waiting = {"place": uuid.uuid4().hex, "since": time.time()}, time.monotonic() + wait_seconds, False
    token = _place.set(place)
    try:
        while True:
            try:
                return action()
            except DeviceBusy as exc:
                if time.monotonic() >= deadline or stopped():
                    raise
                if not waiting:
                    tell(f"Waiting: {exc}")
                    waiting = True
            time.sleep(0.5)
    finally:
        _place.reset(token)
        if waiting:
            with contextlib.suppress(ToolError):  # the action has its result; the Main MCP forgets the place after a few seconds
                main_client().leave(place["place"])


@dataclass
class Holder:
    agent: str
    purpose: str
    since: str
    expires_at: str


@dataclass
class Waiting:
    """A job in the waiting line."""

    agent: str
    purpose: str
    since: float
    resources: list[str]

    def describe(self) -> str:
        since = datetime.fromtimestamp(self.since).strftime("%H:%M:%S")
        return f"{self.agent}: {self.purpose}, for {', '.join(self.resources)}, since {since}"


@dataclass
class _Held:
    holder: Holder
    timer: threading.Timer
    job: object | None  # set if a background job took the lock for itself


class MainClient:
    """The connection of this process to the Main MCP. It connects again after a restart of the Main MCP."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._id = uuid.uuid4().hex
        self._mutex = threading.Lock()
        self._socket: socket.socket | None = None
        self._claims: dict[str, dict] = {}
        self._watching = False

    def _connect(self) -> None:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(ANSWER_SECONDS)
        try:
            connection.connect(str(self._path))
            self._socket, self._file = connection, connection.makefile("rb")
            answer = self._send({"action": "hello", "client": self._id, "claims": list(self._claims.values())})
            for resource in answer["lost"]:  # only if the Main MCP has lost its state
                self._claims.pop(resource, None)
        except BaseException:
            self._socket = None
            connection.close()
            raise

    def _send(self, message: dict) -> dict:
        self._socket.sendall(json.dumps(message).encode() + b"\n")
        line = self._file.readline()
        if not line.endswith(b"\n"):
            raise ConnectionError("the connection was closed")
        return json.loads(line)

    def _close(self) -> None:
        if self._socket:
            self._file.close()
            self._socket.close()
            self._socket = None

    def _ask(self, message: dict, wait_seconds: float = CONNECT_SECONDS) -> dict:
        """Send a message, and send it again after a restart. Every action can be repeated without harm."""
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                if self._socket is None:
                    self._connect()
                answer = self._send(message)
                break
            except (OSError, ValueError) as exc:
                self._close()
                if time.monotonic() >= deadline:
                    raise ToolError(
                        f"The Main MCP does not answer at {self._path}: {exc}. "
                        "Start it with: systemctl --user start lnxdev-main_mcp (or: lnxdev-main_mcp serve)"
                    ) from None
            time.sleep(0.1)
        if "error" in answer:
            raise ToolError(f"The Main MCP reports: {answer['error']}")
        return answer

    def claim(self, resource: str, holder: Holder, mcps: Iterable[str] = ()) -> Claim | None:
        """Register the use of a resource. Return who uses it if it is not free, or who is next in the waiting line."""
        entry = self._entry(resource, holder, mcps)
        with self._mutex:
            answer = self._ask({"action": "claim", "claim": entry, "place": _place.get()})
            if answer.get("in_line"):
                first = answer["holder"]
                raise DeviceBusy(f"{resource} is kept for {first['agent']}, {first['purpose']!r}, which is next in the waiting line.")
            if not answer["ok"]:
                return Claim(**answer["holder"])
            self._claims[resource] = entry
            if not self._watching:
                self._watching = True
                threading.Thread(target=self._watch, daemon=True).start()
        return None

    @staticmethod
    def _entry(resource: str, holder: Holder, mcps: Iterable[str]) -> dict:
        device = load_config().devices.get(resource)
        return {"resource": resource, **asdict(holder), "mcps": list(mcps), "equipments": device.equipments if device else []}

    def wait(self, resource: str, holder: Holder) -> None:
        """Take a place in the line for something that another job of this process uses."""
        if place := _place.get():
            self.request("wait", claim=self._entry(resource, holder, ()), place=place)

    def leave(self, place: str) -> None:
        with self._mutex:
            self._ask({"action": "leave", "place": place}, 0)

    def waiting(self) -> list[Waiting]:
        """Return the waiting line, the next job first."""
        return [Waiting(**entry) for entry in self.request("status").get("waiting", [])]

    def has(self, resource: str) -> bool:
        return resource in self._claims

    def release(self, resource: str) -> None:
        with self._mutex:
            self._claims.pop(resource, None)
            try:
                self._ask({"action": "release", "resource": resource}, 0)
            except ToolError:
                pass  # the next connection tells the Main MCP what is still in use

    def progress(self, resource: str, text: str) -> None:
        with self._mutex:
            try:
                self._ask({"action": "progress", "resource": resource, "text": text}, 0)
            except ToolError:
                pass  # only for information

    def status(self) -> list[Claim]:
        with self._mutex:
            return [Claim(**claim) for claim in self._ask({"action": "status"})["claims"]]

    def same_account(self) -> bool:
        """Only then the Main MCP starts Sub MCPs for this process."""
        try:
            return self._path.stat().st_uid == os.getuid()
        except OSError:
            self.status()  # says why the Main MCP cannot be used
            raise

    def request(self, action: str, **fields: object) -> dict:
        """Use the request and response queues of the Main MCP."""
        with self._mutex:
            return self._ask({"action": action, **fields})

    def _watch(self) -> None:
        """Register again soon after a restart of the Main MCP."""
        while True:
            time.sleep(CHECK_SECONDS)
            with self._mutex:
                try:
                    self._ask({"action": "status"}, 0)
                except ToolError:
                    pass


_clients: dict[Path, MainClient] = {}
_clients_mutex = threading.Lock()


def main_client() -> MainClient:
    path = load_config().lock_dir / SOCKET
    with _clients_mutex:
        if path not in _clients:
            _clients[path] = MainClient(path)
        return _clients[path]


class LockManager:
    """What this process has reserved."""

    def __init__(self, on_release: Callable[[str], None]) -> None:
        self._on_release = on_release  # called while the device is still reserved
        self._mutexes: dict[str, threading.Lock] = {}  # one per device, so that devices do not wait for each other
        self._held: dict[str, _Held] = {}
        self._clients: dict[str, MainClient] = {}

    def _mutex(self, name: str) -> threading.Lock:
        return self._mutexes.setdefault(name, threading.Lock())

    def acquire(
        self,
        name: str,
        agent: str,
        purpose: str,
        timeout_seconds: int,
        job: object | None = None,
        mcps: Iterable[str] = (),
    ) -> Holder:
        """Lock a device, or extend the lock if this process already holds it.

        A background job passes itself as job. An agent that locks the device meanwhile takes over the lock.
        A pipeline run passes the Sub MCPs that it uses as mcps.
        """
        with self._mutex(name):
            current = self._held.get(name)
            now = datetime.now(UTC)
            holder = Holder(
                agent=agent,
                purpose=purpose,
                since=current.holder.since if current else now.isoformat(timespec="seconds"),
                expires_at=(now + timedelta(seconds=timeout_seconds)).isoformat(timespec="seconds"),
            )
            if job and current:
                main_client().wait(name, holder)
                raise DeviceBusy(f"{name} is locked by {current.holder.agent} for {current.holder.purpose!r}.")
            client = self._clients.setdefault(name, main_client()) if current else main_client()
            if other := client.claim(name, holder, mcps):
                text = f"{name} is" if other.resource == name else f"{name} uses the same hardware as {other.resource}, which is"
                raise DeviceBusy(f"{text} locked by {other.agent} for {other.purpose!r} until {other.expires_at}.")
            self._clients[name] = client

            timer = threading.Timer(timeout_seconds, self._expire, args=(name,))
            timer.daemon = True
            if current:
                current.timer.cancel()
            self._held[name] = _Held(holder, timer, job)
            timer.start()
            return holder

    def release(self, name: str) -> None:
        with self._mutex(name):
            if name not in self._held:
                raise ToolError(f"{name} is not locked by this connection. The lock may have expired.")
            self._release(name)

    def release_job(self, name: str, job: object) -> None:
        """Release the lock of a background job, unless it has ended or an agent has taken it over."""
        with self._mutex(name):
            held = self._held.get(name)
            if held and held.job is job:
                self._release(name)

    def progress(self, name: str, text: str) -> None:
        if name in self._held:
            self._clients[name].progress(name, text)

    def held(self, name: str) -> bool:
        """Return whether this process holds the lock, for an agent or for a background job."""
        return name in self._held

    def held_by_agent(self, name: str) -> bool:
        held = self._held.get(name)
        return held is not None and held.job is None

    @contextlib.contextmanager
    def holding(self, name: str) -> Iterator[None]:
        """Require the lock and keep it from expiring during a short operation."""
        with self._mutex(name):
            if name not in self._held:
                raise ToolError(f"{name} is not locked by this connection. Call lock_device first.")
            if not self._clients[name].has(name):
                raise ToolError(f"The Main MCP has lost the lock of {name} and gave it to someone else.")
            yield

    def _expire(self, name: str) -> None:
        with self._mutex(name):
            held = self._held.get(name)
            # The lock may have been released or extended while this timer was firing.
            if held and held.timer is threading.current_thread():
                self._release(name)

    def _release(self, name: str) -> None:
        held = self._held.pop(name)
        held.timer.cancel()
        try:
            self._on_release(name)
        finally:
            self._clients.pop(name).release(name)

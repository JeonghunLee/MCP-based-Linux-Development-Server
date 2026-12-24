"""Exclusive device locks based on flock(2).

Each agent connection runs its own server process, so the process that holds the
flock is the lock owner. The kernel releases the lock when that process exits,
and the same lock file also excludes `flock` commands run in a terminal.
"""

import fcntl
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError


class DeviceBusy(ToolError):
    """Someone else is using the device."""


@dataclass
class Holder:
    agent: str
    purpose: str
    since: str
    expires_at: str


@dataclass
class _Held:
    fd: int
    holder: Holder
    timer: threading.Timer
    job: object | None  # set if a background job took the lock for itself


def process_start(pid: int) -> str | None:
    """Return the start time of a process, which tells apart reused PIDs."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return stat.rpartition(")")[2].split()[19]


def _open(path: Path) -> int:
    flags = os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW
    while True:
        try:
            return os.open(path, flags)
        except FileNotFoundError:
            pass
        try:
            fd = os.open(path, flags | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            continue
        os.fchmod(fd, 0o666)  # let other accounts use the lock regardless of umask
        return fd


def _read_holder(fd: int) -> Holder | None:
    """Return who holds the lock, or None if it was taken outside this server."""
    try:
        data = json.loads(os.pread(fd, 65536, 0))
        if process_start(data["pid"]) != data["process_start"]:
            return None  # left behind by a process that has exited
        return Holder(**data["holder"])
    except (ValueError, KeyError, TypeError):
        return None


def _write_holder(fd: int, holder: Holder) -> None:
    pid = os.getpid()
    data = {"pid": pid, "process_start": process_start(pid), "holder": asdict(holder)}
    os.ftruncate(fd, 0)
    os.pwrite(fd, json.dumps(data).encode(), 0)


class LockManager:
    """Locks held by this server process."""

    def __init__(self, on_release: Callable[[str], None]) -> None:
        self._on_release = on_release  # called while the device is still locked
        self._mutexes: dict[str, threading.Lock] = {}  # one per device, so that devices do not wait for each other
        self._held: dict[str, _Held] = {}

    def _mutex(self, name: str) -> threading.Lock:
        return self._mutexes.setdefault(name, threading.Lock())

    def acquire(
        self, name: str, path: Path, agent: str, purpose: str, timeout_seconds: int, job: object | None = None
    ) -> Holder:
        """Lock a device, or extend the lock if this process already holds it.

        A background job passes itself as job. An agent that locks the device meanwhile takes over the lock.
        """
        with self._mutex(name):
            current = self._held.get(name)
            if job and current:
                raise DeviceBusy(f"{name} is locked by {current.holder.agent} for {current.holder.purpose!r}.")
            fd = current.fd if current else self._lock_file(name, path)
            now = datetime.now(UTC)
            holder = Holder(
                agent=agent,
                purpose=purpose,
                since=current.holder.since if current else now.isoformat(timespec="seconds"),
                expires_at=(now + timedelta(seconds=timeout_seconds)).isoformat(timespec="seconds"),
            )
            try:
                _write_holder(fd, holder)
            except OSError as exc:
                if not current:
                    os.close(fd)
                raise ToolError(f"Cannot write lock file {path}: {exc.strerror}") from exc

            timer = threading.Timer(timeout_seconds, self._expire, args=(name,))
            timer.daemon = True
            if current:
                current.timer.cancel()
            self._held[name] = _Held(fd, holder, timer, job)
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

    def held(self, name: str) -> bool:
        """Return whether this process holds the lock, for an agent or for a background job."""
        return name in self._held

    def held_by_agent(self, name: str) -> bool:
        held = self._held.get(name)
        return held is not None and held.job is None

    @contextmanager
    def holding(self, name: str) -> Iterator[None]:
        """Require the lock and keep it from expiring during a short operation."""
        with self._mutex(name):
            if name not in self._held:
                raise ToolError(f"{name} is not locked by this connection. Call lock_device first.")
            yield

    def status(self, name: str, path: Path) -> tuple[bool, Holder | None]:
        """Return whether a device is locked, and by whom if known."""
        if held := self._held.get(name):  # without waiting for a running operation
            return True, held.holder
        try:
            fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        except FileNotFoundError:
            return False, None
        except OSError as exc:
            raise ToolError(f"Cannot open lock file {path}: {exc.strerror}") from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False, None
        except BlockingIOError:
            return True, _read_holder(fd)
        finally:
            os.close(fd)

    def _lock_file(self, name: str, path: Path) -> int:
        try:
            fd = _open(path)
        except OSError as exc:
            raise ToolError(f"Cannot open lock file {path}: {exc.strerror}") from exc
        # status() takes a shared lock for an instant, so one failure does not prove the device is in use.
        for attempt in range(5):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if attempt < 4:
                    time.sleep(0.05)
        else:
            holder = _read_holder(fd)
            os.close(fd)
            if holder is None:
                raise DeviceBusy(f"{name} is in use by a process outside the MCP server.")
            raise DeviceBusy(
                f"{name} is locked by {holder.agent} for {holder.purpose!r} until {holder.expires_at}."
            )
        return fd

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
            os.ftruncate(held.fd, 0)
        finally:
            os.close(held.fd)

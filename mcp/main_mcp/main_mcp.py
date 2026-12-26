"""lnxdev-main_mcp: the part of the Main MCP that always runs. It knows who uses which board, instrument, and pipeline.

Every MCP server and every pipeline keeps one connection to it. What a process has registered belongs to it until it
releases it or ends. Jobs that wait for a device stand in line: first come, first served. If the Main MCP restarts, the processes that are still alive keep what they had.
It also keeps the request and response queues of the Sub MCPs that are processes of their own, and starts and ends
these processes: the local LLM, building, profiling, and one for each board that an agent has reserved.
"""

import argparse
import contextlib
import fcntl
import json
import os
import shutil
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from main_mcp.config import DEVICE_NAME
from main_mcp.process_name import show_command, show_mcp
from main_mcp.request_queue import RequestQueue, SubMcpProcess

# Each MCP has a folder of its own in lock_dir
SOCKET = "main_mcp/main.sock"
STATE = "main_mcp/state.json"
RESULTS = "main_mcp/results.json"
MOST_RESULTS = 50
AREAS = ("build", "profiling")  # Sub MCPs that need no board
WAITER_SECONDS = 5  # a job in the waiting line asks twice a second; after this time it has given up
MESSAGE_LIMIT = 16 * 1024 * 1024  # a request to the local LLM contains its input


@dataclass
class Claim:
    resource: str  # a device, or for example pipeline/hello in /home/me/project
    client: str  # the process that uses it; stays the same when it connects again
    pid: int
    process_start: str | None
    agent: str
    purpose: str
    since: str
    expires_at: str
    progress: str = ""
    mcps: list[str] = field(default_factory=list)  # the Sub MCPs that a pipeline run uses
    equipments: list[str] = field(default_factory=list)  # instruments that are the same hardware as this board

    def hardware(self) -> set[str]:
        return {self.resource, *self.equipments}


@dataclass
class Waiter:
    """A job in the waiting line. It keeps its place until it has everything that it needs, or gives up."""

    place: str
    client: str
    agent: str
    purpose: str
    since: float
    resources: list[str] = field(default_factory=list)  # what was in use when it asked
    hardware: set[str] = field(default_factory=set)
    seen: float = 0


def process_start(pid: int) -> str | None:
    """Return the start time of a process, which tells apart reused PIDs."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return stat.rpartition(")")[2].split()[19]


class Registry:
    """What is in use. Every change is saved before it is confirmed."""

    def __init__(self, directory: Path) -> None:
        self._path = directory / STATE
        self._mutex = threading.Lock()
        self._claims: dict[str, Claim] = {}
        self._connections: dict[str, object] = {}  # the current connection of each client
        self._line: dict[str, Waiter] = {}  # not saved: after a restart the jobs ask again, with the time when they came
        try:
            saved = [Claim(**entry) for entry in json.loads(self._path.read_text(encoding="utf-8"))]
        except FileNotFoundError:
            saved = []
        except (ValueError, TypeError) as exc:
            print(f"{self._path} cannot be read, so it is ignored: {exc}", file=sys.stderr)
            saved = []
        self._claims = {claim.resource: claim for claim in saved}

    def _forget_dead(self) -> None:
        """Release what belongs to processes that ended while nobody was connected to them."""
        for name, claim in list(self._claims.items()):
            if claim.client not in self._connections and process_start(claim.pid) != claim.process_start:
                del self._claims[name]

    def _save(self) -> None:
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(claim) for claim in self._claims.values()], indent=2), encoding="utf-8")
        os.replace(temporary, self._path)

    def hello(self, connection: object, client: str, pid: int, claims: list[dict]) -> dict:
        """Connect a client. Its list replaces what is known, because it may have released something meanwhile."""
        with self._mutex:
            self._connections[client] = connection
            self._forget_dead()
            self._claims = {name: claim for name, claim in self._claims.items() if claim.client != client}
            lost = []
            for entry in claims:
                claim = Claim(**entry | {"client": client, "pid": pid, "process_start": process_start(pid)})
                if self._other_user(claim):
                    lost.append(claim.resource)
                else:
                    self._claims[claim.resource] = claim
            self._save()
        return {"ok": True, "lost": lost}

    def goodbye(self, connection: object, client: str) -> None:
        with self._mutex:
            if self._connections.get(client) is not connection:
                return  # it has already connected again
            del self._connections[client]
            self._line = {place: waiter for place, waiter in self._line.items() if waiter.client != client}
            self._claims = {name: claim for name, claim in self._claims.items() if claim.client != client}
            self._save()

    def claim(self, client: str, pid: int, entry: dict, place: dict | None = None) -> dict:
        """Give a resource to a client. With a place, the job waits in line if it is in use: first come, first served."""
        with self._mutex:
            self._forget_dead()
            claim = Claim(**entry | {"client": client, "pid": pid, "process_start": process_start(pid)})
            if other := self._other_user(claim):
                self._wait(client, entry, claim, place)
                return {"ok": False, "holder": asdict(other)}
            extended = claim.resource in self._claims and self._claims[claim.resource].client == client
            if not extended and (first := self._first_in_line(claim, place)):
                self._wait(client, entry, claim, place)
                return {"ok": False, "holder": asdict(claim) | {"agent": first.agent, "purpose": first.purpose}, "in_line": True}
            self._claims[claim.resource] = claim
            self._save()
        return {"ok": True}

    def wait(self, client: str, entry: dict, place: dict) -> dict:
        """Put a job into the line for something that another job of the same process uses."""
        with self._mutex:
            self._wait(client, entry, Claim(**entry, client=client, pid=0, process_start=None), place)
        return {"ok": True}

    def _wait(self, client: str, entry: dict, claim: Claim, place: dict | None) -> None:
        if not place:
            return
        name = str(place["place"])
        waiter = self._line.setdefault(name, Waiter(name, client, entry["agent"], entry["purpose"], float(place["since"])))
        if claim.resource not in waiter.resources:
            waiter.resources.append(claim.resource)
        waiter.hardware |= claim.hardware()
        waiter.seen = time.monotonic()

    def _waiting(self) -> list[Waiter]:
        self._line = {place: waiter for place, waiter in self._line.items() if time.monotonic() - waiter.seen < WAITER_SECONDS}
        return sorted(self._line.values(), key=lambda waiter: waiter.since)

    def _first_in_line(self, claim: Claim, place: dict | None) -> Waiter | None:
        """Return the job that comes before this one.

        A job that cannot start yet, because something else that it needs is in use, holds nobody up. So jobs
        never wait for each other in a circle.
        """
        used = {name for other in self._claims.values() for name in other.hardware()}
        for waiter in self._waiting():
            if place and waiter.place == place["place"]:
                return None
            if waiter.hardware & claim.hardware() and not waiter.hardware & used:
                return waiter
        return None

    def leave(self, client: str, place: str) -> dict:
        with self._mutex:
            if place in self._line and self._line[place].client == client:
                del self._line[place]
        return {"ok": True}

    def _other_user(self, claim: Claim) -> Claim | None:
        """Return the claim of another client on the same hardware, which can have another name."""
        others = (other for other in self._claims.values() if other.client != claim.client)
        return next((other for other in others if other.hardware() & claim.hardware()), None)

    def release(self, client: str, resource: str) -> dict:
        with self._mutex:
            if resource in self._claims and self._claims[resource].client == client:
                del self._claims[resource]
                self._save()
        return {"ok": True}

    def progress(self, client: str, resource: str, text: str) -> dict:
        with self._mutex:
            claim = self._claims.get(resource)
            if claim and claim.client == client:
                claim.progress = text  # not saved: the next step reports again
        return {"ok": True}

    def owner(self, resource: str) -> str | None:
        with self._mutex:
            claim = self._claims.get(resource)
            return claim and claim.client

    def is_current(self, connection: object, client: str) -> bool:
        with self._mutex:
            return self._connections.get(client) is connection

    def status(self) -> dict:
        with self._mutex:
            self._forget_dead()
            line = [{key: getattr(waiter, key) for key in ("agent", "purpose", "since", "resources")} for waiter in self._waiting()]
            return {"ok": True, "claims": [asdict(claim) for claim in self._claims.values()], "waiting": line}


class Results:
    """The latest finished jobs, for all agents. The details are in their result folders."""

    def __init__(self, directory: Path) -> None:
        self._path = directory / RESULTS
        self._mutex = threading.Lock()
        try:
            self._jobs = [dict(job) for job in json.loads(self._path.read_text(encoding="utf-8"))][-MOST_RESULTS:]
        except (OSError, ValueError, TypeError):
            self._jobs = []

    def add(self, job: dict) -> dict:
        """Add a job, or update it after its next run."""
        statistics = job["statistics"]
        entry = {key: str(job[key] or "")[:500] for key in ("job_id", "pipeline", "board", "directory", "folder")}
        entry |= {"runs": int(statistics["runs"]), "failed_runs": int(statistics["failed_runs"])}
        entry["ended"] = datetime.now().astimezone().isoformat(timespec="seconds")
        with self._mutex:
            self._jobs = [other for other in self._jobs if other["folder"] != entry["folder"]] + [entry]
            self._jobs = self._jobs[-MOST_RESULTS:]
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._jobs, indent=2), encoding="utf-8")
            os.replace(temporary, self._path)
        return {"ok": True}

    def latest(self) -> dict:
        with self._mutex:
            return {"ok": True, "jobs": self._jobs[::-1]}


class SubMcp:
    def __init__(self, module: str, arguments: list[str], folder: Path, client: str = "", **settings: int) -> None:
        self.client = client  # that has reserved the board
        self.queue = RequestQueue(**settings)
        self.process = SubMcpProcess(module, arguments, self.queue, folder)


class SubMcps:
    """The Sub MCPs that are processes of their own."""

    def __init__(self, directory: Path, registry: Registry) -> None:
        self._directory = directory
        self._socket = str(directory / SOCKET)
        self._registry = registry
        self._mutex = threading.Lock()
        self.local_llm = SubMcp("sub_mcp.local_llm.llm_mcp", [self._socket], directory / "sub_mcp" / "local-llm")
        self.boards: dict[str, SubMcp] = {}
        self.areas: dict[tuple[str, str], SubMcp] = {}  # by area and configuration file

    def all(self) -> list[SubMcp]:
        with self._mutex:
            return [self.local_llm, *self.areas.values(), *self.boards.values()]

    def queue(self, message: dict) -> RequestQueue:
        with self._mutex:
            if "board" in message:
                sub_mcp = self.boards.get(message["board"])
            elif "area" in message:
                sub_mcp = self.areas.get((message["area"], message["config"]))
            else:
                sub_mcp = self.local_llm
        return sub_mcp.queue if sub_mcp else RequestQueue()  # an ended one knows no request

    def jobs(self) -> dict:
        """Return the number of unfinished jobs of each area."""
        with self._mutex:
            areas = [(area, sub_mcp.queue.unanswered()) for (area, _), sub_mcp in self.areas.items()]
        return {"ok": True, "areas": {name: sum(count for area, count in areas if area == name) for name in AREAS}}

    def of_process(self, pid: int) -> RequestQueue | None:
        return next((sub_mcp.queue for sub_mcp in self.all() if sub_mcp.process.is_process(pid)), None)

    def submit(self, client: str, uid: int, message: dict) -> dict:
        board, area, environment = message.get("board"), message.get("area"), None
        if board is None and area is None:
            sub_mcp = self.local_llm
        else:
            if uid != os.getuid():  # the process has the rights of this account, for example its SSH keys
                return {"ok": False, "error": "this Sub MCP is only for the account of the Main MCP"}
            environment = {**os.environ, "LNXDEV_MCP_CONFIG": str(message["config"])}
        if area is not None:
            if area not in AREAS:
                return {"ok": False, "error": f"unknown area {area!r}"}
            with self._mutex:
                key = area, message["config"]
                if key not in self.areas:
                    module = f"sub_mcp.{area}.{area}_mcp"
                    self.areas[key] = SubMcp(module, [self._socket], self._directory / "sub_mcp" / area, attempts=1)
                sub_mcp = self.areas[key]
        elif board is not None:
            if not isinstance(board, str) or not DEVICE_NAME.fullmatch(board):  # it becomes the name of a folder
                return {"ok": False, "error": f"invalid name of a board: {board!r}"}
            with self._mutex:
                if self._registry.owner(board) != client:
                    return {"ok": False, "error": f"{board} is not locked by this connection"}
                if board not in self.boards:
                    # A job that was cut off is never repeated: it may have changed the board.
                    arguments = [self._socket, board]
                    kind, name = ("equipment", "equipment") if message.get("equipment") else ("boards", "board")
                    folder = self._directory / "sub_mcp" / kind / board
                    self.boards[board] = SubMcp(f"sub_mcp.{kind}.{name}_mcp", arguments, folder, client, attempts=1)
                sub_mcp = self.boards[board]
        answer = sub_mcp.queue.submit(client, message["request"])
        sub_mcp.process.start(environment)
        return answer

    def end_boards(self, client: str, board: str | None = None) -> None:
        """End the processes of a client before its boards are released, so that the next one finds them free."""
        with self._mutex:
            names = [name for name, sub_mcp in self.boards.items() if sub_mcp.client == client and board in (None, name)]
            ended = [self.boards.pop(name) for name in names]
        for sub_mcp in ended:
            sub_mcp.process.close()

    def check(self) -> None:
        with self._mutex:
            lost = [(sub.client, name) for name, sub in self.boards.items() if self._registry.owner(name) != sub.client]
        for client, name in lost:
            self.end_boards(client, name)
        for sub_mcp in self.all():
            sub_mcp.process.check()

    def client_is_gone(self, client: str) -> None:
        with self._mutex:
            shared = [self.local_llm, *self.areas.values()]
        for sub_mcp in shared:
            sub_mcp.queue.forget(client)
        self.end_boards(client)

    def close(self) -> None:
        for sub_mcp in self.all():
            sub_mcp.process.close()


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        registry: Registry = self.server.registry
        sub_mcps: SubMcps = self.server.sub_mcps
        credentials = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid, uid, _ = struct.unpack("3i", credentials)
        client = ""
        try:
            while line := self.rfile.readline(MESSAGE_LIMIT):
                try:
                    message = json.loads(line)
                    action = message["action"]
                    if action == "hello":
                        client = str(message["client"])
                        answer = registry.hello(self, client, pid, message["claims"])
                    elif action == "status":
                        answer = registry.status()
                    elif action == "results":
                        answer = self.server.results.latest()
                    elif not client:
                        answer = {"ok": False, "error": "hello must come first"}
                    elif action == "claim":
                        answer = registry.claim(client, pid, message["claim"], message.get("place"))
                    elif action == "wait":
                        answer = registry.wait(client, message["claim"], message["place"])
                    elif action == "leave":
                        answer = registry.leave(client, message["place"])
                    elif action == "release":
                        sub_mcps.end_boards(client, message["resource"])
                        answer = registry.release(client, message["resource"])
                    elif action == "progress":
                        answer = registry.progress(client, message["resource"], str(message["text"])[:500])
                    elif action == "report":
                        answer = self.server.results.add(message["job"])
                    elif action == "submit":
                        answer = sub_mcps.submit(client, uid, message)
                    elif action == "response":
                        answer = sub_mcps.queue(message).response(client, message["id"])
                    elif action == "forget":
                        answer = sub_mcps.queue(message).forget(client, message["id"])
                    elif action == "jobs":
                        answer = sub_mcps.jobs()
                    elif action == "waiting":
                        answer = sub_mcps.local_llm.queue.waiting()
                    elif action in ("take", "respond") and not (queue := sub_mcps.of_process(pid)):
                        answer = {"ok": False, "error": "only a Sub MCP may do this"}
                    elif action == "take":
                        answer = queue.take(float(message["seconds"]))
                    elif action == "respond":
                        answer = queue.respond(message["id"], message["response"])
                    else:
                        answer = {"ok": False, "error": f"unknown action {action!r}"}
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    answer = {"ok": False, "error": f"bad message: {exc!r}"}
                except OSError as exc:  # nothing is confirmed that could not be saved
                    answer = {"ok": False, "error": f"cannot save the state: {exc}"}
                self.wfile.write(json.dumps(answer).encode() + b"\n")
        except OSError:
            pass  # the client is gone
        finally:
            if client:
                if registry.is_current(self, client):
                    sub_mcps.client_is_gone(client)
                with contextlib.suppress(OSError):
                    registry.goodbye(self, client)


class MainMcp(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 64

    def __init__(self, directory: Path) -> None:
        (directory / SOCKET).parent.mkdir(parents=True, exist_ok=True)
        # Kept open, so that a second Main MCP cannot start. It is not a device lock.
        self._single = (directory / "main_mcp" / "main.pid").open("a")
        try:
            fcntl.flock(self._single, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._single.close()
            raise SystemExit(f"A Main MCP is already running in {directory}.") from None
        self.registry = Registry(directory)
        self.results = Results(directory)
        path = directory / SOCKET
        path.unlink(missing_ok=True)
        self.sub_mcps = SubMcps(directory, self.registry)
        super().__init__(str(path), _Handler)
        os.chmod(path, 0o666)  # other accounts share the boards; they can only register, not control

    def service_actions(self) -> None:
        """Called by the main loop. The mutex shows that the registry does not hang."""
        self.sub_mcps.check()
        now = time.monotonic()
        if now >= getattr(self, "_next_sign", 0):
            self.registry.status()
            _notify("WATCHDOG=1")
            self._next_sign = now + 2

    def server_close(self) -> None:
        super().server_close()
        self.sub_mcps.close()
        self._single.close()


def _notify(text: str) -> None:
    """Tell systemd that the service is ready or alive."""
    if address := os.environ.get("NOTIFY_SOCKET"):
        address = "\0" + address[1:] if address.startswith("@") else address
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock, contextlib.suppress(OSError):
            sock.sendto(text.encode(), address)


def _serve(directory: Path) -> int:
    with MainMcp(directory) as server:
        def stop(*_: object) -> None:
            threading.Thread(target=server.shutdown, daemon=True).start()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        print(f"The Main MCP is running in {directory}.", flush=True)
        _notify("READY=1")
        server.serve_forever(poll_interval=0.5)
    return 0


def describe_result(job: dict) -> str:
    result = "failed" if job["failed_runs"] else "passed"
    return f"{result}  {job['pipeline']}, {job['board']}: {job['failed_runs']} of {job['runs']} runs failed, {job['folder']}"


def _print_status() -> int:
    from main_mcp.locks import main_client
    from main_mcp.mcp_status import read_mcp_status, run_time

    claims = main_client().status()
    print("The Main MCP is running." + ("" if claims else " Nothing is in use."))
    for claim in claims:
        text = f"{claim.resource}: {claim.agent}, {claim.purpose}, since {claim.since}"
        if claim.progress:
            text += f", {claim.progress}"
        print(f"{text}, {run_time(claim).describe()}")
    if jobs := main_client().request("results")["jobs"][:5]:
        print("\nLatest results:")
    for job in jobs:
        print(f"  {describe_result(job)}")
    print("\nSub MCPs:")
    for entry in read_mcp_status():
        same = f" (same hardware as {', '.join(entry.same_hardware)})" if entry.same_hardware else ""
        print(f"  {entry.status:<9} {entry.name}{same}" + (f": {entry.error}" if entry.error else ""))
        for user in entry.used_by:
            print(f"            used by {user}")
        for number, waiter in enumerate(entry.waiting, start=1):
            print(f"            waiting {number}. {waiter}")
    return 0


def _use(arguments: argparse.Namespace) -> int:
    from main_mcp.config import load_config
    from main_mcp.locks import DeviceBusy, LockManager, when_free

    if arguments.device not in load_config().devices:
        raise SystemExit(f"Unknown device {arguments.device!r}.")
    if not shutil.which(arguments.command[0]):
        raise SystemExit(f"{arguments.command[0]} was not found.")
    locks = LockManager(lambda _: None)
    try:
        when_free(lambda: locks.acquire(arguments.device, "terminal", " ".join(arguments.command)[:200], 86400), arguments.wait)
    except DeviceBusy as exc:
        print(exc, file=sys.stderr)
        return 2
    process = subprocess.Popen(arguments.command)
    # The command gets Ctrl+C itself. The device must stay registered until it has ended.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: process.terminate())
    code = process.wait()
    locks.release(arguments.device)
    return code if code >= 0 else 128 - code


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-main_mcp", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    serve = commands.add_parser("serve", help="run the Main MCP; systemd does this")
    serve.add_argument("--dir", type=Path, help="instead of lock_dir in server.toml")
    commands.add_parser("status", help="show what is in use")
    use = commands.add_parser("use", help="run a command in the terminal while a device is reserved for it")
    use.add_argument("--wait", type=float, default=0, metavar="SECONDS", help="wait for a device that is in use")
    use.add_argument("device")
    use.add_argument("command", nargs=argparse.REMAINDER, help="the command and its arguments")
    arguments = parser.parse_args()
    show_command()
    from mcp.server.mcpserver.exceptions import ToolError

    try:
        if arguments.action == "serve":
            from main_mcp.config import load_config

            show_mcp("main_mcp")
            return _serve(arguments.dir or load_config().lock_dir)
        if arguments.action == "status":
            return _print_status()
        if arguments.command[:1] == ["--"]:
            del arguments.command[0]
        if not arguments.command:
            parser.error("use needs a command")
        return _use(arguments)
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

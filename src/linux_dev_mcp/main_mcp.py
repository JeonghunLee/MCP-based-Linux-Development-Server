"""linux-dev-main: the part of the Main MCP that always runs. It knows who uses which board, instrument, and pipeline.

Every MCP server and every pipeline keeps one connection to it. What a process has registered belongs to it until it
releases it or ends. If the Main MCP restarts, the processes that are still alive keep what they had.
It also keeps the request and response queue of the local LLM, and restarts the Sub MCP that works on it.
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
from pathlib import Path

from linux_dev_mcp.request_queue import RequestQueue, SubMcpProcess

SOCKET = "main.sock"
STATE = "main-state.json"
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
                if entry["resource"] in self._claims:
                    lost.append(entry["resource"])
                else:
                    self._claims[entry["resource"]] = Claim(
                        **entry | {"client": client, "pid": pid, "process_start": process_start(pid)}
                    )
            self._save()
        return {"ok": True, "lost": lost}

    def goodbye(self, connection: object, client: str) -> None:
        with self._mutex:
            if self._connections.get(client) is not connection:
                return  # it has already connected again
            del self._connections[client]
            self._claims = {name: claim for name, claim in self._claims.items() if claim.client != client}
            self._save()

    def claim(self, client: str, pid: int, entry: dict) -> dict:
        with self._mutex:
            self._forget_dead()
            current = self._claims.get(entry["resource"])
            if current and current.client != client:
                return {"ok": False, "holder": asdict(current)}
            self._claims[entry["resource"]] = Claim(
                **entry | {"client": client, "pid": pid, "process_start": process_start(pid)}
            )
            self._save()
        return {"ok": True}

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

    def status(self) -> dict:
        with self._mutex:
            self._forget_dead()
            return {"ok": True, "claims": [asdict(claim) for claim in self._claims.values()]}


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        registry: Registry = self.server.registry
        queue: RequestQueue = self.server.queue
        local_llm: SubMcpProcess = self.server.local_llm
        credentials = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid = struct.unpack("3i", credentials)[0]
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
                    elif not client:
                        answer = {"ok": False, "error": "hello must come first"}
                    elif action == "claim":
                        answer = registry.claim(client, pid, message["claim"])
                    elif action == "release":
                        answer = registry.release(client, message["resource"])
                    elif action == "progress":
                        answer = registry.progress(client, message["resource"], str(message["text"])[:500])
                    elif action == "submit":
                        answer = queue.submit(client, message["request"])
                        local_llm.start()
                    elif action == "response":
                        answer = queue.response(client, message["id"])
                    elif action == "forget":
                        answer = queue.forget(client, message["id"])
                    elif action == "waiting":
                        answer = queue.waiting()
                    elif action in ("take", "respond") and not local_llm.is_process(pid):
                        answer = {"ok": False, "error": "only the Local LLM MCP may do this"}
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
                queue.forget(client)
                with contextlib.suppress(OSError):
                    registry.goodbye(self, client)


class MainMcp(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 64

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        # Kept open, so that a second Main MCP cannot start. It is not a device lock.
        self._single = (directory / "main.pid").open("a")
        try:
            fcntl.flock(self._single, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._single.close()
            raise SystemExit(f"A Main MCP is already running in {directory}.") from None
        self.registry = Registry(directory)
        path = directory / SOCKET
        path.unlink(missing_ok=True)
        self.queue = RequestQueue()
        self.local_llm = SubMcpProcess("linux_dev_mcp.llm_mcp", path, self.queue)
        super().__init__(str(path), _Handler)
        os.chmod(path, 0o666)  # other accounts share the boards; they can only register, not control

    def service_actions(self) -> None:
        """Called by the main loop. The mutex shows that the registry does not hang."""
        self.local_llm.check()
        now = time.monotonic()
        if now >= getattr(self, "_next_sign", 0):
            self.registry.status()
            _notify("WATCHDOG=1")
            self._next_sign = now + 2

    def server_close(self) -> None:
        super().server_close()
        self.local_llm.close()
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


def _print_status() -> int:
    from linux_dev_mcp.locks import main_client
    from linux_dev_mcp.mcp_status import read_mcp_status, run_estimate

    claims = main_client().status()
    print("The Main MCP is running." + ("" if claims else " Nothing is in use."))
    for claim in claims:
        text = f"{claim.resource}: {claim.agent}, {claim.purpose}, since {claim.since}"
        if claim.progress:
            text += f", {claim.progress}"
        if time_estimate := run_estimate(claim):
            text += f", usually {time_estimate.usual_seconds:g} s, slow {time_estimate.slow_seconds:g} s"
        print(text)
    print("\nSub MCPs:")
    for entry in read_mcp_status():
        print(f"  {entry.status:<9} {entry.name}" + (f": {entry.error}" if entry.error else ""))
    return 0


def _use(arguments: argparse.Namespace) -> int:
    from linux_dev_mcp.config import load_config
    from linux_dev_mcp.locks import DeviceBusy, LockManager

    if arguments.device not in load_config().devices:
        raise SystemExit(f"Unknown device {arguments.device!r}.")
    if not shutil.which(arguments.command[0]):
        raise SystemExit(f"{arguments.command[0]} was not found.")
    locks, deadline = LockManager(lambda _: None), time.monotonic() + arguments.wait
    while True:
        try:
            locks.acquire(arguments.device, "terminal", " ".join(arguments.command)[:200], 86400)
            break
        except DeviceBusy as exc:
            if time.monotonic() >= deadline:
                print(exc, file=sys.stderr)
                return 2
        time.sleep(0.5)
    process = subprocess.Popen(arguments.command)
    # The command gets Ctrl+C itself. The device must stay registered until it has ended.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: process.terminate())
    code = process.wait()
    locks.release(arguments.device)
    return code if code >= 0 else 128 - code


def main() -> int:
    parser = argparse.ArgumentParser(prog="linux-dev-main", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    serve = commands.add_parser("serve", help="run the Main MCP; systemd does this")
    serve.add_argument("--dir", type=Path, help="instead of lock_dir in devices.toml")
    commands.add_parser("status", help="show what is in use")
    use = commands.add_parser("use", help="run a command in the terminal while a device is reserved for it")
    use.add_argument("--wait", type=float, default=0, metavar="SECONDS", help="wait for a device that is in use")
    use.add_argument("device")
    use.add_argument("command", nargs=argparse.REMAINDER, help="the command and its arguments")
    arguments = parser.parse_args()
    from mcp.server.mcpserver.exceptions import ToolError

    try:
        if arguments.action == "serve":
            from linux_dev_mcp.config import load_config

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

"""Runs the script of a pipeline. Its command "step" comes back here through a socket, one step at a time."""

import json
import os
import socket
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

REQUEST_LIMIT = 4 * 1024 * 1024  # a request has the environment of the script

# on_failure runs once after a failure, in the same shell, so that it knows the variables of the script.
PREAMBLE = r"""
set -eo pipefail
step() { "$LDM_PYTHON" -I "$LDM_STEP" "$@"; }
_ldm_end() {
    local code=$?
    trap - EXIT
    set +e
    if ((code)) && declare -F on_failure >/dev/null; then
        export LDM_CHECK=1
        on_failure
    fi
    exit "$code"
}
trap _ldm_end EXIT
source "$1"
"""


def script_command(script: Path) -> list[str]:
    return ["bash", "-c", PREAMBLE, script.name, str(script)]


class StepServer:
    """Answers the steps of one script. After the script has ended, close() waits for the step that still runs."""

    def __init__(self, do_step: Callable[[dict], dict]) -> None:
        self._do_step = do_step
        self._folder = tempfile.TemporaryDirectory(prefix="ldm-")  # only for this account
        path = Path(self._folder.name) / "socket"
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.bind(str(path))
        self._socket.listen()
        self._socket.settimeout(0.1)
        self._ended = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self.environment = {
            "LDM_SOCKET": str(path),
            "LDM_PYTHON": sys.executable,
            "LDM_STEP": str(Path(__file__).with_name("step.py")),
        }

    def __enter__(self) -> "StepServer":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._ended.set()
        self._thread.join()
        self._socket.close()
        self._folder.cleanup()

    def _serve(self) -> None:
        while True:
            try:
                connection, _ = self._socket.accept()
            except TimeoutError:
                if self._ended.is_set():
                    return
                continue
            with connection:
                connection.settimeout(10)
                try:
                    message = json.loads(connection.makefile("rb").readline(REQUEST_LIMIT))
                    try:
                        answer = self._do_step(message)
                    except Exception as exc:  # the script must not wait forever
                        answer = {"ok": False, "text": str(exc) or repr(exc)}
                    connection.sendall(json.dumps(answer).encode() + b"\n")
                except (OSError, ValueError):
                    pass  # the script has been ended


def script_environment(variables: dict[str, str], server: StepServer) -> dict[str, str]:
    return {**os.environ, **variables, **server.environment}

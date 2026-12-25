"""Commands on the Linux of a board through SSH."""

import shlex
import subprocess
import time

from mcp.server.mcpserver.exceptions import ToolError

OPTIONS = ["-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]
LOST = 255  # the exit code of ssh itself
REFUSED = ("Permission denied", "Host key verification failed", "Bad configuration")  # waiting does not help


def _ssh(host: str, command: str, seconds: float) -> tuple[int, str]:
    process = subprocess.run(
        ["setpriv", "--pdeathsig", "KILL", "ssh", *OPTIONS, "--", host, command],
        stdin=subprocess.DEVNULL,  # stdin of the server carries the MCP protocol
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=max(0.1, seconds),
    )
    return process.returncode, process.stdout.decode(errors="replace")


def run_ssh_command(host: str, command: list[str], timeout_seconds: float) -> tuple[int, str]:
    """Wait until the login works, for example after a boot, then run the command once.

    Return its exit code and output.
    """
    deadline = time.monotonic() + timeout_seconds
    reason = "no answer"
    while True:
        try:
            code, output = _ssh(host, "true", min(15, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            code, output = LOST, "no answer"
        if code == 0:
            break
        reason = output.strip()[-500:] or f"exit code {code}"
        if any(text in output for text in REFUSED):
            raise ToolError(f"The SSH login was refused: {reason}")
        if time.monotonic() + 1 >= deadline:
            raise ToolError(f"The SSH login did not work within {timeout_seconds:g} seconds: {reason}")
        time.sleep(1)
    try:
        code, output = _ssh(host, shlex.join(command), deadline - time.monotonic())
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or b"").decode(errors="replace").strip()
        raise ToolError(
            f"The SSH command did not end within {timeout_seconds:g} seconds. Received: {text[-2000:] or 'nothing'}"
        ) from None
    if code == LOST:
        raise ToolError(f"The SSH connection was lost, or the command ended with 255: {output.strip()[-2000:]}")
    return code, output

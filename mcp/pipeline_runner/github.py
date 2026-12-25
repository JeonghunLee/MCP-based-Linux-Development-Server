"""lnxdev-github-mcp: the official GitHub MCP server, for the agents and for the issue runner.

It is not written here: "lnxdev-github-mcp install" downloads it from github.com/github/github-mcp-server into
mcp/tools. This file starts it with only the tools that [github] in server.toml allows.
"""

import argparse
import asyncio
import hashlib
import json
import os
import platform
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DEFAULT_PATH, load_github_toolsets, load_tools_dir

NAME = "github-mcp-server"
VERSION = "2.4.2"
URL = "https://github.com/github/github-mcp-server/releases/download"
CHECKSUMS = {
    "x86_64": "47a084424b711175ab45c596722d8c1c0bbbde0d23002c02702d7fdf1c67da9c",
    "arm64": "612118fc5c876ff6fdfee377584f482bdb95f352a502fa5821a72a3ade4b7908",
}
TOKEN = "GITHUB_PERSONAL_ACCESS_TOKEN"
TOKEN_FILE = DEFAULT_PATH.with_name("github-token")
CALL_SECONDS = 60


def install() -> Path:
    machine = {"aarch64": "arm64"}.get(platform.machine(), platform.machine())
    if machine not in CHECKSUMS:
        raise ToolError(f"There is no {NAME} for {machine}.")
    with urllib.request.urlopen(f"{URL}/v{VERSION}/{NAME}_Linux_{machine}.tar.gz", timeout=60) as response:
        data = response.read()
    return unpack(data, CHECKSUMS[machine], load_tools_dir())


def unpack(data: bytes, checksum: str, folder: Path, name: str = NAME, member: str = NAME) -> Path:
    """Check the archive and take only the program out of it."""
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ToolError("The download is damaged or not the expected version, so it was not installed.")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as file:
        file.write(data)
        file.seek(0)
        with tarfile.open(fileobj=file) as archive:
            program = archive.extractfile(member).read()
    temporary = folder / f".{name}.new"
    temporary.write_bytes(program)
    temporary.chmod(0o755)
    os.replace(temporary, folder / name)  # an agent can still be using the old one
    return folder / name


def read_token() -> str:
    """Return the token from the environment or from the file, or "" without one."""
    if token := os.environ.get(TOKEN, "").strip():
        return token
    path = TOKEN_FILE.expanduser()
    try:
        if path.stat().st_mode & 0o077:
            raise ToolError(f"Other accounts can read the GitHub token. Run: chmod 600 {path}")
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""
    except OSError as exc:
        raise ToolError(f"Cannot read {path}: {exc.strerror}") from exc


def server(toolsets: list[str]) -> tuple[list[str], dict[str, str]]:
    """Return the command of the server and its environment."""
    program = load_tools_dir() / NAME
    if not program.is_file():
        raise ToolError(f"{program} does not exist. Install it with: lnxdev-github-mcp install")
    token = read_token()
    environment = {key: value for key, value in os.environ.items() if key != TOKEN}
    return [str(program), "stdio", "--toolsets", ",".join(toolsets)], environment | ({TOKEN: token} if token else {})


def call(tool: str, repository: str, **arguments: object) -> object:
    """Call one tool for a repository and return its answer."""
    command, environment = server(["issues"])
    if TOKEN not in environment:
        raise ToolError(
            "The issue runner needs a GitHub token, because nobody can log in for it. Create a fine-grained token for "
            f"only {repository} with Issues: read and write, and save it in {TOKEN_FILE} with chmod 600."
        )
    owner, name = repository.split("/")

    async def run() -> object:
        parameters = StdioServerParameters(command=command[0], args=command[1:], env=environment)
        async with Client(parameters, read_timeout_seconds=CALL_SECONDS) as client:
            return await client.call_tool(tool, {"owner": owner, "repo": name, **arguments})

    try:
        result = asyncio.run(run())
    except Exception as exc:
        raise ToolError(f"The GitHub MCP did not answer {tool}: {exc}") from None
    text = "".join(getattr(item, "text", "") for item in result.content)
    if result.is_error:
        raise ToolError(f"The GitHub MCP refused {tool}: {text[-500:]}")
    try:
        return json.loads(text)
    except ValueError:
        raise ToolError(f"The GitHub MCP gave an unknown answer to {tool}.") from None


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-github-mcp", description="The official GitHub MCP server. Without an action, it runs for an agent.")
    parser.add_argument("action", nargs="?", choices=["install"], help="download it into mcp/tools")
    try:
        if parser.parse_args().action == "install":
            print(f"{NAME} {VERSION} is in {install()}")
            return 0
        command, environment = server(load_github_toolsets())
        os.execve(command[0], ["lnxdev-github-mcp", *command[1:]], environment)  # the name that ps shows
    except (ToolError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

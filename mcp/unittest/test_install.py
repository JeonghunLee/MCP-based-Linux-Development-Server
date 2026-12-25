"""scripts/install_server.py through a fake ssh: it installs into an empty home directory, and again as an update."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
CONTENT = ("pyproject.toml", "mcp", "examples", "scripts")


@pytest.fixture
def install(tmp_path):
    """Return a function that installs, and the home directory of the server."""
    repository, home, programs = (tmp_path / name for name in ("repository", "home", "programs"))
    for folder in (repository, home, programs):
        folder.mkdir()
    for name in CONTENT:
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, repository / name, ignore=shutil.ignore_patterns("*.elf", "*.o", "__pycache__", "*.egg-info"))
        else:
            shutil.copy(ROOT / name, repository)
    git = ["git", "-C", str(repository), "-c", "user.name=test", "-c", "user.email=test@example.com"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "test"]):
        subprocess.run([*git, *command], check=True)
    # Like ssh, it passes one line to the shell of the server.
    (programs / "ssh").write_text(f'#!/bin/sh\n[ "$1" = me@server ] || exit 9\nshift\nHOME={home} exec sh -c "$*"\n')
    (programs / "ssh").chmod(0o755)
    cache = subprocess.run([sys.executable, "-m", "pip", "cache", "dir"], capture_output=True, text=True).stdout.strip()
    environment = {key: value for key, value in os.environ.items() if key != "LINUX_DEV_MCP_CONFIG"}
    environment |= {"PATH": f"{programs}:{os.environ['PATH']}", "PIP_CACHE_DIR": cache or str(tmp_path / "cache")}

    def run(*arguments):
        command = [sys.executable, str(repository / "scripts" / "install_server.py"), *arguments]
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=180)

    return run, home


def test_install_and_update(install):
    run, home = install
    first = run("me@server", "--no-service")
    assert first.returncode == 0, first.stdout + first.stderr
    workspace = home / "workspace"
    assert {path.name for path in workspace.iterdir()} == {"project-main", "mcp", "result"}
    assert {path.name for path in (workspace / "mcp").iterdir()} == {
        "configs", "pipeline_runner", "tools", "pytest", "main_mcp", "sub_mcp"
    }
    assert not [path for path in (workspace / "mcp").rglob("*.py") if "pytest" not in path.parts] and (workspace / "project-main" / "hello.s").exists()
    assert {path.name for path in (workspace / "mcp" / "configs").iterdir()} == {
        "README.md", "supported_list.txt", "devices.toml", "esp32.cfg", "server.toml", "pytest.test_equipments.digilent.toml",
        "pytest.test_equipments.ftdi.toml", "pytest.test_equipments.power_supply.toml", "pytest.test_equipments.saleae.toml",
    }

    def pipelines():
        command = [home / ".local/bin/lnxdev-pipeline", "list"]
        return subprocess.run(command, env={**os.environ, "HOME": str(home)}, capture_output=True, text=True, check=True).stdout

    assert f"hello: MOCK sim-1, in {workspace}/project-main" in pipelines()
    tests = subprocess.run([home / ".local/bin/lnxdev-board-test", "list"], env={**os.environ, "HOME": str(home)}, capture_output=True, text=True)
    assert "CT-UART-001" in tests.stdout and "smoke" in tests.stdout, tests.stderr
    assert "step boot" in pipelines()
    pytest_command = [home / ".local/bin/lnxdev-pytest", "-q", workspace / "mcp/pytest"]
    (workspace / "project-main/hello.elf").write_bytes(b"\x7fELF\x01" + bytes(13) + b"\x28\x00")
    subprocess.run(pytest_command, cwd=workspace / "project-main", check=True, env={**os.environ, "HOME": str(home)})

    # An update keeps what belongs to the server, and a project with another name gets no second folder.
    settings, hello = workspace / "mcp/configs/server.toml", workspace / "mcp/pipeline_runner/hello/hello.toml"
    settings.write_text(settings.read_text().replace("project-main", "my-board"))
    hello.write_text("# mine\n" + hello.read_text())
    (workspace / "project-main").rename(workspace / "my-board")
    (workspace / "mcp/tools/README.md").unlink()
    conftest = workspace / "mcp/pytest/conftest.py"
    newest = conftest.read_text()
    for path in (conftest, home / ".local/share/lnxdev-mcp/files/pytest/conftest.py"):
        path.write_text("# an older version that nobody has changed\n")
    # Before the update, the folders have their old names.
    settings_folder, old_folder = home / ".config/lnxdev-mcp", home / ".config/linux-dev-mcp"
    settings_folder.rename(old_folder)
    (old_folder / "github-token").write_text("secret\n")
    (old_folder / "github-token").chmod(0o600)
    (home / ".local/share/linux-dev-mcp").mkdir()
    (home / ".local/share/lnxdev-mcp/files").rename(home / ".local/share/linux-dev-mcp/files")
    second = run("me@server", "--no-service")
    assert second.returncode == 0, second.stdout + second.stderr
    assert "pytest/conftest.py is updated" in second.stdout and conftest.read_text() == newest
    assert "hello/hello.toml is kept" in second.stdout and "tools/README.md is new" in second.stdout
    assert hello.read_text().startswith("# mine") and not (workspace / "project-main").exists()
    assert f"in {workspace}/my-board" in pipelines()
    token = settings_folder / "github-token"
    assert token.read_text() == "secret\n" and token.stat().st_mode & 0o777 == 0o600 and "secret" not in second.stdout
    assert old_folder.is_symlink() and (old_folder / "devices.toml").exists()  # the old names still work
    for old, new in (("linux-dev-pipeline", "lnxdev-pipeline"), ("linux-dev-main", "lnxdev-main_mcp"), ("linux-dev-mcp", "lnxdev-agent_mcp")):
        assert (home / ".local/bin" / old).resolve() == home / ".local/share/lnxdev-mcp/bin" / new


def test_wrong_target(install):
    run, _ = install
    for arguments in ([], ["-oProxyCommand=x"], ["a", "--local"], ["a;b"]):
        assert run(*arguments).returncode == 2
    assert run("other").returncode == 9

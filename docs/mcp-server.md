# MCP Server

The server runs on Linux and talks to AI agents over STDIO, either locally or through SSH.

## Install over SSH

Log in to the Linux development server, clone the repository, and run the setup script:

```bash
ssh dev-server
mkdir -p ~/workspace && cd ~/workspace
git clone https://github.com/JeonghunLee/MCP-based-Linux-Development-Server.git project-main
cd project-main
bash scripts/setup.sh
```

The script creates `.venv`, installs the project, runs the tests, and prints the commands that connect an agent. Run it again after pulling changes.

### VS Code

Connect with **Remote-SSH: Connect to Host**, open `~/workspace/project-main`, and choose **Tasks: Run Task**.

| Task | Action |
| :--- | :--- |
| Setup: Install | Run `scripts/setup.sh` |
| Test: Pytest | Run the tests |
| Docs: Serve | Serve this site on port 8000 |
| Docs: Build Strict | Build this site and fail on warnings |

## Connect an Agent

Replace `dev-server` with a host from your `~/.ssh/config`. SSH must log in with a key, because STDIO cannot answer a password prompt.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add linux-dev -- ~/workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

## Tools

| Tool | Description | Changes device state |
| :--- | :--- | :--- |
| `get_system_info` | OS, kernel, CPU, memory, root disk, and uptime | No |

# MCP Server

The server runs on Linux and talks to AI agents over STDIO, either locally or through SSH.

## Install

On the Linux development server:

```bash
cd ~/workspace/project-main
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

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

# System Architecture

<br/>

!!! abstract "System Architecture"
    The local LLM and all MCP servers run on the **Linux development server**. Remote AI agents connect through SSH or HTTP to the **Main MCP** (Master), which always runs, is reached through STDIO, and keeps all queues in memory. SSH and HTTP share one request queue and one response queue. Requests first enter the FIFO request queue. The scheduler knows the status, all queues, all jobs, and the devices in use, so that nothing runs twice and no device is used twice at the same time. Every Sub MCP keeps its own status and reports it to the Main MCP at every change and at an interval. The Main MCP keeps one job status for each Sub MCP and each pipeline run in real time and gives work only to one that is idle. **Most of the work is a pipeline**, a macro that repeats fast: the **Pipeline Runner** is a command without MCP that runs it directly with the Linux native tools. All Sub MCPs that belong to it change their status to `pipeline`, and it has priority over single jobs. A **Monitor MCP** checks them and restarts one that is dead, and a **watchdog** (`systemd`) does the same for the Main MCP. Every board has its own **Target Board MCP**, a virtual one in QEMU (**Mock**) as well as a real one (**HIL**), and their results are reported apart. The status of every job and every Sub MCP, with time estimates from earlier runs, goes back to the agents through the response queue. The Main MCP passes each single job to the **Sub MCP** (Slave) of that area, which controls targets and test equipment through test interfaces.
    The agents give commands and analyze. The [Local LLM](tools/local-llm.md) is their Sub Agent: it takes jobs such as CI/CD/CT, Git, and logs from its queue, registers a pipeline for them, sorts the failures, and reports the results to the agents. Its main work is repeated tests.
    This page describes the planned system. For what works today, see [Tool Overview](tools/overview.md).

--8<-- "README.md:architecture"

## Main MCP and Sub MCP

<br/>

--8<-- "README.md:mcp-servers"

!!! info "Pipelines"
    What the system runs, from the build to the UART and SSH analysis, is described in [Pipeline Plan](pipeline-plan.md).

!!! info "Available now"
    One MCP server, `linux-dev-mcp`, provides all implemented tools. The split into Main, Monitor, and Sub MCP is planned.
    Only the queue of the local LLM exists, as files in `lock_dir`. The request queue with its check for duplicates, the limit of one AI agent for each project, the response queue, time estimates for waiting jobs, the request and response queues of the Sub MCPs, the STDIO connector, the scheduler, and assigning several devices at once are planned. The Pipeline Runner already works as the command `linux-dev-pipeline`, see [Pipeline](tools/pipeline.md).
    The **first part of the Main MCP always runs** as the service `linux-dev-main`, with `systemd` as its watchdog. Every device and every pipeline run is registered there, and `get_job_status` shows them. With at least 5 passed runs of the same pipeline, it also shows when a run usually ends and when a slow one does. `get_mcp_status` shows from this which Sub MCP areas are `idle`, `busy`, used by a `pipeline`, or in `error` because a tool or a cable is missing; the other states need Sub MCPs that run as processes of their own. See [Tool Overview](tools/overview.md#tools).
    Today every connection still starts its own server process with the tools, and a pipeline of `run_pipeline` stops when the agent disconnects. The STDIO connector will change this. `linux-dev-pipeline` does not depend on a connection.
    `collect_logs` reads UART logs of a board, and `/proc` and `/sys` of the development server. On the board, a pipeline reads them with `uart_command` or `ssh_command`. Collecting `dmesg` and profiles through the local LLM is planned.
    Pipelines save their logs and reports in `result/<job_id>/`. `report.md` there is the report for people, and it says whether the board was `MOCK` or `HIL`. After `delegate_work` it also has the summary of the local LLM. One report with a Mock and a HIL part is planned. The Cortex-M3 [Virtual Board](tools/virtual-board.md) in QEMU works today; the ARM64 board with Linux is planned.
    `linux-dev-mcp-issues` already writes results to GitHub issues and saves a Markdown report for each. MkDocs pages and HTML reports are planned.

## Component Roles

<br/>

--8<-- "README.md:roles"

## MCP Transport

<br/>

--8<-- "README.md:transport"

!!! info "Available now"
    The server supports **STDIO**, either as a local process or through SSH, as described in [Install and Connect](mcp-server.md). The HTTP gateway is planned.

## Native Tools and MCP Tools

<br/>

--8<-- "README.md:native-tools"

## Target Interfaces

<br/>

--8<-- "README.md:interfaces"

## Development Environment

<br/>

--8<-- "README.md:environment"

!!! success "Next"
    [Install and Connect](mcp-server.md)

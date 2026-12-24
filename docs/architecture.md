# System Architecture

<br/>

!!! abstract "System Architecture"
    AI agents reach the **MCP server** through SSH or HTTP. The server uses native Linux tools to control targets and test equipment through test interfaces.
    The agents give commands and analyze. The [Local LLM](tools/local-llm.md) does the easy work: CI/CD/CT, Git, and logs.
    This page describes the planned system. For what works today, see [Tool Overview](tools/overview.md).

--8<-- "README.md:architecture"

## Component Roles

<br/>

--8<-- "README.md:roles"

## MCP Transport

<br/>

--8<-- "README.md:transport"

!!! info "Available now"
    The server supports **STDIO**, either as a local process or through SSH. Streamable HTTP is planned.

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

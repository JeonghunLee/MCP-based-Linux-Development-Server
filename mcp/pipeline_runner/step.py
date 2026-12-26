"""The command "step" in the script of a pipeline. It asks the runner to do one step and waits for the result.

It runs once for each step, so it imports nothing of the server.
"""

import json
import os
import shlex
import socket
import sys

USAGE = """step <name> <command> [arguments ...]     run a command
step <name> --with TOOL <command>          run it with perf, memcheck, helgrind, massif, callgrind,
                                          gprof, uftrace,
                                          strace, ltrace, gdb, time, vmstat, tcpdump, or usbmon
step flash                                flash the firmware of the TOML file
step <name> --expect TEXT [--send TEXT]   wait for a text on the UART
step <name> --uart "COMMAND"              run a command on the console of the board
step <name> --ssh "COMMAND"               run a command on the board through SSH
step <name> --power cycle|on|off|measure  use the power supply of the board
step <name> --gdb "COMMAND" ...           run GDB commands, in this order
step <name> --profile SECONDS             measure where the firmware spends its time
Also: --pause SECONDS before the step, --timeout SECONDS, --off-seconds SECONDS,
      --min NAME=NUMBER, --max NAME=NUMBER"""

TEXTS = {"--expect": "expect", "--send": "send", "--power": "power", "--with": "profiler"}
NUMBERS = {"--profile": "profile_seconds", "--timeout": "timeout_seconds", "--pause": "pause_seconds", "--off-seconds": "off_seconds"}
COMMANDS = {"--uart": "uart_command", "--ssh": "ssh_command"}


def parse(arguments: list[str]) -> tuple[str, dict]:
    """Return the name of the step and its settings, with the same names as in a TOML file."""
    if not arguments or arguments[0].startswith("-"):
        raise ValueError("the name of the step is missing")
    name, rest, entry = arguments[0], arguments[1:], {}
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option == "--":
            break
        if not rest:
            raise ValueError(f"{option} needs a value")
        value = rest.pop(0)
        if option in TEXTS:
            entry[TEXTS[option]] = value
        elif option in NUMBERS:
            entry[NUMBERS[option]] = float(value)
        elif option in COMMANDS:
            entry[COMMANDS[option]] = shlex.split(value)
        elif option == "--gdb":
            entry.setdefault("gdb", []).append(value)
        elif option in ("--min", "--max"):
            key, _, number = value.partition("=")
            entry.setdefault("values", {}).setdefault(key, {})[option[2:]] = float(number)
        else:
            raise ValueError(f"unknown option {option}")
    if rest:
        entry["command"] = rest
    return name, entry


def main() -> int:
    try:
        name, entry = parse(sys.argv[1:])
    except ValueError as exc:
        print(f"step: {exc}\n{USAGE}", file=sys.stderr)
        return 2
    message = {
        "name": name, "entry": entry, "check": bool(os.environ.get("LDM_CHECK")), "directory": os.getcwd(),
        "environment": {key: value for key, value in os.environ.items() if not key.startswith("LDM_")},
    }  # fmt: skip
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(os.environ["LDM_SOCKET"])
            connection.sendall(json.dumps(message).encode() + b"\n")
            answer = json.loads(connection.makefile("rb").readline())
    except (KeyError, OSError, ValueError):
        print("step: works only directly in the script of a pipeline that lnxdev-pipeline runs", file=sys.stderr)
        return 2
    print(answer["text"], flush=True)
    return 0 if answer["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

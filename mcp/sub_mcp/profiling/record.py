"""Runs a command while a second program records, such as tcpdump: record.py RECORDER... -- COMMAND...

A step of a pipeline starts it, so it imports nothing of the server. It ends with the exit code of the command.
"""

import signal
import subprocess
import sys
import tempfile
import time

START_SECONDS = 5


def text_of(file) -> str:
    file.seek(0)
    return file.read().decode(errors="replace")


def main() -> int:
    split = sys.argv.index("--")
    recorder, command = sys.argv[1:split], sys.argv[split + 1 :]
    with tempfile.TemporaryFile() as messages:
        recording = subprocess.Popen(recorder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=messages)
        deadline = time.monotonic() + START_SECONDS
        # tcpdump says when it listens. Another recorder says nothing and only has to stay alive for a moment.
        while recording.poll() is None and "listening on" not in text_of(messages) and time.monotonic() < deadline:
            time.sleep(0.05)
            if "tcpdump" not in recorder[0]:
                break
        if recording.poll() is not None:
            print(f"{recorder[0]} could not record: {text_of(messages).strip()}", file=sys.stderr)
            return 126
        try:
            code = subprocess.run(command, stdin=subprocess.DEVNULL).returncode
        except OSError as exc:
            print(f"Cannot run {command[0]}: {exc.strerror}", file=sys.stderr)
            code = 127
        if "tcpdump" in recorder[0]:
            time.sleep(0.3)  # the last packets are still on their way to tcpdump
        recording.send_signal(signal.SIGINT)
        try:
            recording.wait(START_SECONDS)
        except subprocess.TimeoutExpired:
            recording.kill()
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())

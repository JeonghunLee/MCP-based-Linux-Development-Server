class MockRecorder:
    """Prepared lines, as the real tools write them."""

    LINES = {
        "perf": ["61.50% _PyEval_EvalFrameDefault (python3.12)", "20.10% read (libc.so.6)"],
        "strace": [
            "% time     seconds  usecs/call     calls    errors syscall",
            " 90.00    0.900000        9000       100           read",
            " 10.00    0.100000        1000       100           write",
        ],
        "vmstat": [
            "Processor: 5% busy, 0% waiting for disks", "Longest queue for the processors: 1",
            "Lowest free memory: 8000000 KiB", "Swapped: 0 KiB/s in all, 3 seconds measured",
        ],
        "tcpdump": ["50 packets in 5 connections", "10 packets  127.0.0.1.22 - 127.0.0.1.40000"],
    }  # fmt: skip

    def __init__(self, tool: str, packets: str = "") -> None:
        self.tool, self.lines = tool, []

    def connect(self) -> None:
        pass

    def stop(self) -> list[str]:
        self.lines = self.LINES[self.tool]
        return self.lines

    def disconnect(self) -> None:
        self.stop()

"""Connect the parts of one fixture and release them in reverse order."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import Protocol


class Part(Protocol):
    def connect(self) -> None: ...

    def disconnect(self) -> None: ...


@contextmanager
def connected(*parts: Part) -> Iterator[None]:
    """Release every connected part, also when a later part fails to connect."""
    with ExitStack() as stack:
        for part in parts:
            part.connect()
            stack.callback(part.disconnect)
        yield

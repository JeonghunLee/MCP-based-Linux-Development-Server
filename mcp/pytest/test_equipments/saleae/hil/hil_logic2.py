"""A Saleae logic analyzer through the automation server of its program Logic 2."""

from __future__ import annotations

import csv
import tempfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from main_mcp.config import DeviceEntry

from ..captures import SaleaeCapture, read_capture

CONNECT_SECONDS = 15


class HILLogic2Controller:
    def __init__(self, name: str, entry: DeviceEntry) -> None:
        self._name, self._entry = name, entry
        self._manager = None

    def connect(self) -> None:
        try:
            from saleae import automation
        except ImportError:
            raise RuntimeError('The package logic2-automation is missing. Install lnxdev-mcp with "[pytest,saleae]".') from None
        self._automation = automation
        host, _, port = self._entry.logic2.rpartition(":")
        try:
            self._manager = automation.Manager.connect(address=host, port=int(port), connect_timeout_seconds=CONNECT_SECONDS)
        except Exception as error:
            raise RuntimeError(f"Logic 2 does not answer at {self._entry.logic2}. Start it with its automation server on.") from error
        try:
            found = [device.device_id for device in self._manager.get_devices(include_simulation_devices=False)]
            wanted = self._entry.serial_number
            found = [device for device in found if wanted in (None, device)]
            if len(found) != 1:
                raise RuntimeError(f"{len(found)} Saleae devices match {self._name}, not one")
        except BaseException:
            self.disconnect()
            raise
        self._device = found[0]

    def disconnect(self) -> None:
        if self._manager is not None:
            self._manager.close()
            self._manager = None

    def capture(self, digital: Sequence[int], analog: Sequence[int], during: Callable[[], None] = lambda: None) -> SaleaeCapture:
        """Record the channels, and call "during" at the beginning, for example to switch the board on."""
        with self._record(digital, analog, during) as capture, tempfile.TemporaryDirectory(prefix="saleae-") as folder:
            capture.export_raw_data_csv(folder, digital_channels=list(digital), analog_channels=list(analog))
            return read_capture(Path(folder), digital, analog, self._entry.capture_seconds)

    def decode(self, analyzer: str, settings: dict[str, object], digital: Sequence[int]) -> list[dict[str, str]]:
        """Record the channels, and return what an analyzer of Logic 2 finds, such as "Async Serial", "SPI", or "I2C"."""
        with self._record(digital, [], lambda: None) as capture, tempfile.TemporaryDirectory(prefix="saleae-") as folder:
            table = Path(folder) / "decoded.csv"
            capture.export_data_table(str(table), [capture.add_analyzer(analyzer, settings=settings)])
            with table.open(encoding="utf-8-sig", newline="") as source:
                return list(csv.DictReader(source))

    @contextmanager
    def _record(self, digital: Sequence[int], analog: Sequence[int], during: Callable[[], None]) -> Iterator[Any]:
        automation, seconds = self._automation, self._entry.capture_seconds
        device = automation.LogicDeviceConfiguration(
            enabled_digital_channels=list(digital),
            digital_sample_rate=self._entry.sample_rate if digital else None,
            enabled_analog_channels=list(analog),
            analog_sample_rate=self._entry.analog_sample_rate if analog else None,
        )
        timed = automation.CaptureConfiguration(capture_mode=automation.TimedCaptureMode(duration_seconds=seconds))
        capture = self._manager.start_capture(
            device_id=self._device, device_configuration=device, capture_configuration=timed
        )
        try:
            during()
            capture.wait(timeout_seconds=seconds + CONNECT_SECONDS)
            yield capture
        finally:
            capture.close()

"""Telling apart USB adapters, with a copy of the files in which Linux describes them."""

import pytest

from sub_mcp.equipment import usb


@pytest.fixture
def plug(tmp_path, monkeypatch):
    root, dev, by_id = tmp_path / "usb", tmp_path / "dev", tmp_path / "by-id"
    for folder in (root, dev, by_id):
        folder.mkdir()
    monkeypatch.setattr(usb, "SYSFS", root)
    monkeypatch.setattr(usb, "BY_ID", by_id)

    def add(name, numbers, ports=(), **texts):
        device = root / name
        device.mkdir()
        vendor, product = numbers.split(":")
        for file, text in {"idVendor": vendor, "idProduct": product, **texts}.items():
            (device / file).write_text(text + "\n")
        for channel, port in enumerate(ports):
            interface = device / f"{name}:1.{channel}"
            (interface / port if port.startswith("ttyUSB") else interface / "tty" / port).mkdir(parents=True)
            (root / interface.name).symlink_to(interface)  # Linux lists interfaces beside the devices
            (dev / port).touch()
            (by_id / f"usb-{name}-if0{channel}").symlink_to(dev / port)

    return add


def test_the_same_chip_in_different_devices(plug):
    plug("1-1", "0403:6014", manufacturer="Digilent", product="Digilent USB Device", serial="TESTA")
    plug("1-2", "0403:6014", ["ttyUSB2"], manufacturer="FTDI", product="Single RS232-HS", serial="TESTB")
    plug("1-3", "046d:c52b", manufacturer="Logitech", product="USB Receiver")
    plug("usb1", "1d6b:0002", product="xHCI Host Controller")
    discovery, adapter = usb.read_adapters()
    assert discovery.id == adapter.id == "0403:6014" and discovery.chip == adapter.chip == "FT232H"
    assert (discovery.kind, discovery.serial_number, discovery.ports) == ("digilent", "TESTA", [])
    assert (adapter.kind, adapter.serial_number, adapter.spi_i2c, adapter.unique) == ("ftdi", "TESTB", True, True)
    assert adapter.ports[0].endswith("by-id/usb-1-2-if00")


def test_channels_and_other_makers(plug):
    plug("3-1", "0403:6011", ["ttyUSB9", "ttyUSB10", "ttyUSB2"], manufacturer="FTDI", serial="TESTC")
    plug("3-2", "10c4:ea60", ["ttyUSB0"], manufacturer="Silicon Labs", serial="0001")
    plug("3-3", "2341:0043", ["ttyACM0"], manufacturer="Arduino", serial="TESTD")
    four, silabs, arduino = usb.read_adapters()
    assert [port[-4:] for port in four.ports] == ["if00", "if01", "if02"]  # in the order of the channels
    assert (silabs.kind, silabs.chip, silabs.spi_i2c) == ("serial", "", False)
    assert arduino.kind == "serial" and len(arduino.ports) == 1


def test_serial_numbers_that_do_not_help(plug):
    plug("1-1", "0403:6001", ["ttyUSB0"], serial="SAME")
    plug("1-2", "0403:6001", ["ttyUSB1"], serial="SAME")
    plug("1-3", "0403:6001", ["ttyUSB2"])
    plug("1-4", "0403:6001", ["ttyUSB3"], serial="OTHER")
    assert [adapter.unique for adapter in usb.read_adapters()] == [False, False, False, True]


def test_which_digilent_device(plug):
    plug("1-9", "0403:6014", manufacturer="FTDI", serial="TESTB")  # an FTDI adapter is never taken for one
    assert "No Digilent" in usb.digilent_error("auto") and "No Digilent" in usb.digilent_error("TESTB")
    plug("1-1", "0403:6014", manufacturer="Digilent", serial="TESTA")
    assert usb.digilent_error("auto") == usb.digilent_error("TESTA") == ""
    assert "not connected" in usb.digilent_error("TESTB")
    plug("1-2", "0403:6010", manufacturer="Digilent", serial="TESTC")
    assert "2 Digilent devices" in usb.digilent_error("auto") and usb.digilent_error("TESTC") == ""


def test_usb_id_of_an_instrument(plug):
    assert "0403:6010 is connected" in usb.usb_error("0403:6010")
    plug("1-1", "0403:6010", ["ttyUSB0", "ttyUSB1"], serial="TESTA")
    assert usb.usb_error("0403:6010") == usb.usb_error("0403:6010", "TESTA") == ""
    assert "not connected" in usb.usb_error("0403:6010", "TESTB")
    plug("1-3", "0403:6014", manufacturer="Digilent", serial="TESTC")
    assert "0403:6014 is connected" in usb.usb_error("0403:6014")  # an Analog Discovery 2 is no FT232H adapter
    plug("1-2", "0403:6010", serial="TESTB")
    assert "Set serial_number" in usb.usb_error("0403:6010") and usb.usb_error("0403:6010", "TESTB") == ""


def test_no_usb(tmp_path, monkeypatch):
    monkeypatch.setattr(usb, "SYSFS", tmp_path / "missing")
    assert usb.read_adapters() == []

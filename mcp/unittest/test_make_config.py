"""lnxdev-config, with a copy of the files in which Linux describes USB devices."""

import shutil
import sys
import tomllib
from pathlib import Path

import pytest

from main_mcp import make_config
from main_mcp.config import load_config, load_pipelines
from sub_mcp.equipment import usb
from test_usb import plug  # noqa: F401, a fixture


@pytest.fixture
def make(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "configs"
    folder.mkdir()
    (folder / "devices.toml").write_text("# mine\n[devices.sim-1]\ntarget = \"qemu-mps2-an385\"\n")
    (folder / "pytest.test_equipments.ftdi.toml").write_text("# only a comment\n")
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(folder / "devices.toml"))

    def run(*arguments):
        monkeypatch.setattr(sys, "argv", ["lnxdev-config", *arguments])
        code = make_config.main()
        output = capsys.readouterr()
        return code, output.out + output.err

    return folder, run


def read(folder, kind):
    return tomllib.loads((folder / f"pytest.test_equipments.{kind}.toml").read_text())["equipment"]


def test_esp_prog_and_analog_discovery(make, plug, tmp_path):  # noqa: F811
    folder, run = make
    plug("1-1", "0403:6014", manufacturer="Digilent", product="Digilent USB Device", serial="TESTA")
    plug("1-2", "0403:6010", ["ttyUSB0", "ttyUSB1"], manufacturer="FTDI", product="Dual RS232-HS", bcdDevice="0700")
    before = {path: path.read_text() for path in folder.iterdir()}
    code, output = run("--product", "ft2232=ESP-Prog")
    assert code == 0 and "Nothing was written" in output
    assert {path: path.read_text() for path in folder.iterdir()} == before

    port = str(tmp_path / "dev" / "ttyUSB1")
    code, output = run("--write", "--product", "ft2232=ESP-Prog", "--board", f"board-a={port}")
    assert code == 0, output
    chip = read(folder, "ftdi")["ft2232"]
    assert (chip["usb_id"], chip["board"], chip["channels"]) == ("0403:6010", "ESP-Prog", {"A": ["jtag"], "B": ["uart"]})
    assert list(chip["input_only_pins"]) == ["ADBUS2"]
    assert read(folder, "digilent")["digilent"]["digilent"] == "auto"
    board = load_config().devices["board-a"]
    assert board.serial.endswith("by-id/usb-1-2-if01") and board.equipments == ["ft2232"]  # also marked as shared
    assert (folder / "devices.toml").read_text().startswith("# mine\n")

    code, output = run("--write")
    assert code == 0 and output.count("already in the settings") == 2 and "Nothing to add" in output


@pytest.mark.parametrize(
    "product, version, name, channels",
    [
        ("6010", "0500", "ft2232d", {"A": 4, "B": 1}),
        ("6010", "0700", "ft2232", {"A": 4, "B": 4}),
        ("6011", "0800", "ft4232", {"A": 4, "B": 4, "C": 1, "D": 1}),
        ("6014", "0900", "ft232h", {"A": 4}),
    ],
)
def test_each_chip_has_its_own_channels(make, plug, product, version, name, channels):  # noqa: F811
    folder, run = make
    plug("1-1", f"0403:{product}", ["ttyUSB0"], serial="TESTA", bcdDevice=version)
    assert run("--write")[0] == 0
    assert {key: len(value) for key, value in read(folder, "ftdi")[name]["channels"].items()} == channels


def test_plain_serial_chips_are_no_instruments(make, plug, tmp_path):  # noqa: F811
    folder, run = make
    plug("1-1", "0403:6001", ["ttyUSB0"], serial="TESTA")
    plug("1-2", "10c4:ea60", ["ttyUSB1"], manufacturer="Silicon Labs", serial="1")
    code, output = run("--write")
    assert code == 0 and output.count("only a UART") == 2 and "Nothing to add" in output
    assert run("--write", "--board", f"board-a={tmp_path}/dev/ttyUSB0")[0] == 0
    assert load_config().devices["board-a"].equipments == []


def test_several_of_the_same_chip(make, plug):  # noqa: F811
    folder, run = make
    plug("1-1", "0403:6010", serial="TESTA")
    plug("1-2", "0403:6010", serial="TESTB")
    assert run("--write")[0] == 0
    assert {name: entry["serial_number"] for name, entry in read(folder, "ftdi").items()} == {
        "ft2232": "TESTA", "ft2232-2": "TESTB"
    }  # fmt: skip
    plug("1-3", "0403:6014", serial="SAME")
    plug("1-4", "0403:6014", serial="SAME")
    code, output = run("--write")
    assert code == 1 and "Connect only one" in output


def test_mistakes_change_nothing(make, plug, tmp_path):  # noqa: F811
    folder, run = make
    plug("1-1", "0403:6014", ["ttyUSB0"], serial="TESTA")
    before = {path: path.read_text() for path in folder.iterdir()}
    for arguments, message in [
        (["--product", "ft232h=ESP-Prog"], "not known for the chip FT232H"),
        (["--product", "other=ESP-Prog"], "New: ft232h"),
        (["--product", "ft232h"], "must look like"),
        (["--board", "sim-1=/dev/null"], "already in the settings"),
        (["--board", "board-a=/dev/missing"], "does not exist"),
    ]:
        code, output = run("--write", *arguments)
        assert code == 1 and message in output, output
    monkey = folder / "pytest.test_equipments.other.toml"
    monkey.write_text("[equipment.ft232h]\n")  # the same name without usb_id: the new one gets another name
    assert run("--write")[0] == 0 and "ft232h-2" in read(folder, "ftdi")
    monkey.unlink()
    assert before.keys() <= set(folder.iterdir())


def test_a_result_that_is_not_valid_is_taken_back(make, plug, monkeypatch):  # noqa: F811
    folder, run = make
    plug("1-1", "0403:6014", serial="TESTA")
    before = {path: path.read_text() for path in folder.iterdir()}
    monkeypatch.setattr(make_config, "table", lambda *_: "[equipment.ft232h]\nusb_id = 1\n")
    code, output = run("--write")
    assert code == 1 and output
    assert {path: path.read_text() for path in folder.iterdir()} == before


def test_supported_list_fits_the_code(make):
    text = (Path(__file__).parents[1] / "configs" / "supported_list.txt").read_text(encoding="utf-8")
    assert make[1]("--supported") == (0, text), "write it again with: lnxdev-config --supported"
    assert all(name in text for name in [*usb.FTDI_CHIPS, *make_config.PRODUCTS])


EXAMPLES = Path(__file__).parents[1] / "configs/examples"


@pytest.mark.parametrize("name", [path.name for path in sorted(EXAMPLES.iterdir()) if path.is_dir()])
def test_examples(make, plug, tmp_path, name):  # noqa: F811
    """Every example fits to a new installation, keeps what is there, and adds nothing twice."""
    folder, run = make
    shutil.copytree(EXAMPLES, folder / "examples")
    shutil.copy(EXAMPLES.parent / "Board-ESP32.cfg", folder)
    pipelines = tmp_path / "pipelines"
    (folder / "server.toml").write_text(f'pipelines_dir = "{pipelines}"\n[folders]\nmcp = "{tmp_path}"\nproject = "{tmp_path}"\n')
    pipelines.mkdir()
    (pipelines / "pipeline_runner.toml").write_text('directory = "{project}"\n')
    before = load_config().devices["sim-1"]
    assert name in run("--example")[1]
    code, output = run("--example", name)
    assert code == 0 and "Nothing was written" in output and len(load_config().devices) == 1

    code, output = run("--example", name, "--write")
    assert code == 0, output
    devices = load_config().devices
    assert devices["sim-1"] == before and len(devices) > 1
    good, bad = load_pipelines()
    assert not bad and set(good) == {path.stem for path in (EXAMPLES / name).glob("pipelines/*/*.toml")}
    assert not any(entry.allow_outputs for entry in devices.values())
    assert ("psu.example" in output.split("Set these")[-1]) == (name in ("Board-Linux", "Board-Bench"))
    code, output = run("--example", name, "--write")
    assert code == 0 and "Nothing to add" in output and load_config().devices == devices


def test_example_with_the_connected_adapter(make, plug, tmp_path):  # noqa: F811
    folder, run = make
    shutil.copytree(EXAMPLES, folder / "examples")
    shutil.copy(EXAMPLES.parent / "Board-ESP32.cfg", folder)
    (folder / "server.toml").write_text(f'[folders]\nmcp = "{tmp_path}"\n')
    plug("1-2", "0403:6010", ["ttyUSB7"], manufacturer="FTDI", product="Dual RS232-HS", bcdDevice="0700")
    assert run("--example", "Board-ESP32", "--write")[0] == 0
    assert "ttyUSB1" not in load_config().devices["Board-ESP32"].serial
    assert run("--example", "nothing")[0] == 1


def test_example_of_the_server():
    """server.toml of the example is complete, so that it can also be used as it is."""
    values = tomllib.loads((EXAMPLES / "Server-JH/server.toml").read_text(encoding="utf-8"))
    assert values["issues"]["hil"] is False and values["issues"]["repository"] == values["db_branch"]["repository"] == "owner/name"
    assert tomllib.loads((EXAMPLES.parent / "server.toml").read_text(encoding="utf-8")).items() <= values.items()

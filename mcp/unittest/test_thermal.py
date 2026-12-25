"""The analysis of thermal images."""

import math
import subprocess
import sys

import pytest

from sub_mcp.equipment.thermal import Area, ThermalImage, final_temperature, read_csv


def image(hot=80.0):
    rows = [[25.0] * 10 for _ in range(6)]
    rows[2][3], rows[2][4], rows[5][9] = hot, 60.0, 50.0
    return ThermalImage(tuple(map(tuple, rows)))


def test_places_and_areas():
    board = image()
    assert board.hottest() == (80, 3, 2) and board.part(Area("a", 8, 4, 2, 2)).hottest() == (50, 1, 1)
    assert [(spot.x, spot.y, spot.pixels) for spot in board.hot_spots(40)] == [(3, 2, 2), (9, 5, 1)]
    assert board.hot_spots(80) == [] and board.rise_since(image(75)).hottest() == (5, 3, 2)
    with pytest.raises(ValueError, match="outside"):
        board.part(Area("a", 9, 0, 2, 1))
    with pytest.raises(ValueError, match="same number"):
        ThermalImage(((1.0, 2.0), (1.0,)))


def test_final_temperature():
    warm_up = [25 + 40 * (1 - math.exp(-second / 30)) for second in range(0, 60, 2)]
    assert final_temperature(warm_up, 2) == pytest.approx((65, 30))
    for values in ([25.0] * 9, [1.0, 2.0, 3.0]):
        with pytest.raises(ValueError):
            final_temperature(values, 1)


@pytest.mark.parametrize("separator, comma", [(",", "."), (";", ","), ("\t", ".")])
def test_files_of_camera_programs(tmp_path, separator, comma):
    lines = ["Emissivity" + separator + "0" + comma + "95"]
    lines += [separator.join(f"{value:.1f}".replace(".", comma) for value in row) + separator for row in image().rows]
    (tmp_path / "x.csv").write_text("\ufeff" + "\n".join(lines), encoding="utf-8")
    assert read_csv(tmp_path / "x.csv") == image()


def test_command(tmp_path):
    for name, hot in (("before", 30), ("board", 80)):
        (tmp_path / f"{name}.csv").write_text("\n".join(",".join(map(str, row)) for row in image(hot).rows))
    command = [sys.executable, "-m", "sub_mcp.equipment.thermal", "board.csv"]
    options = ["--before", "before.csv", "--area", "cpu=2,1,4,3", "--limit", "40", "--svg", "out/board.svg"]
    result = subprocess.run([*command, *options], cwd=tmp_path, capture_output=True, text=True, check=True)
    lines = result.stdout.splitlines()
    assert "highest 80.00 at x=3 y=2" in lines and "cpu 80.00" in lines and "cpu_rise 50.00" in lines and "hot_spots 2" in lines
    picture = (tmp_path / "out/board.svg").read_text(encoding="utf-8")
    assert picture.startswith("<svg") and ">cpu</text>" in picture and "80.0 °C" in picture
    result = subprocess.run([*command, "--area", "cpu=9,9,9,9"], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2 and "the area cpu is outside" in result.stderr

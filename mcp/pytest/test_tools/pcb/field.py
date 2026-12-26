"""Runs in openEMS: openems-python field.py <width> <height> <permittivity> <result>. Lengths in mm.

It sends a short pulse along a track on a board, and writes one line for each frequency: Hz, ohm, effective permittivity.
"""

import sys
import tempfile
from pathlib import Path

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS

width, height, permittivity = map(float, sys.argv[1:4])
result = Path(sys.argv[4]).resolve()  # openEMS changes the working folder
FASTEST = 6e9  # Hz
LENGTH = 80.0  # with 40 mm the place of the measurement is too near to the source: 6 % too much
SIDE, AIR = 6 * height + 2 * width, 8 * height + width
LIGHT = 299_792_458

simulation = openEMS(EndCriteria=1e-4)
simulation.SetGaussExcite(FASTEST / 2, FASTEST / 2)
simulation.SetBoundaryCond(["PML_8", "PML_8", "MUR", "MUR", "PEC", "MUR"])  # the lower side is the copper below the track
space = ContinuousStructure()
simulation.SetCSX(space)
mesh = space.GetGrid()
mesh.SetDeltaUnit(1e-3)
fine = min(width / 8, height / 3)
third = np.array([-2, 1]) * fine / 3  # the edge of the copper lies between two lines, which is more exact
mesh.AddLine("x", np.linspace(-LENGTH / 2, LENGTH / 2, 161))
mesh.AddLine("y", np.concatenate([[0, -SIDE, SIDE], width / 2 - third, -width / 2 + third]))
mesh.SmoothMeshLines("y", fine, 1.3)
mesh.AddLine("z", np.linspace(0, height, 7))
mesh.AddLine("z", [height + AIR])
mesh.SmoothMeshLines("z", height, 1.3)

board = space.AddMaterial("board", epsilon=permittivity)
board.AddBox([-LENGTH / 2, -SIDE, 0], [LENGTH / 2, SIDE, height])
copper = space.AddMetal("copper")
ports = [
    simulation.AddMSLPort(1, copper, [-LENGTH / 2, -width / 2, height], [0, width / 2, 0], "x", "z", excite=-1, FeedShift=5, MeasPlaneShift=LENGTH / 4, priority=10),
    simulation.AddMSLPort(2, copper, [LENGTH / 2, -width / 2, height], [0, width / 2, 0], "x", "z", MeasPlaneShift=LENGTH / 4, priority=10),
]
with tempfile.TemporaryDirectory(prefix="openems-") as folder:
    simulation.Run(folder, verbose=0, numThreads=2)
    frequencies = np.linspace(1e9, 5e9, 9)
    ports[0].CalcPort(folder, frequencies)
effective = (np.real(ports[0].beta) * LIGHT / (2 * np.pi * frequencies)) ** 2
rows = zip(frequencies, np.real(ports[0].Z_ref), effective)
result.write_text("".join(" ".join(f"{value:.6g}" for value in row) + "\n" for row in rows), encoding="ascii")

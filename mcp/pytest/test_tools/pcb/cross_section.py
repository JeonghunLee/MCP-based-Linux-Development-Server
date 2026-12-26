"""Calculates the impedance of tracks from the cross section of a board: pcb-python cross_section.py < cases.json

It solves the electric field with finite differences, once with the materials and once with air. Lengths in mil (0.0254 mm).
A case: widths (one track, or two for a pair), space between them, thickness of the copper, z of its lower side,
layers [from, to, permittivity] or [from, to, permittivity, side] for a mask only around the tracks, and covered:
is there copper above, too?
"""

import json
import math
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import spsolve

FINE, GROW, COARSE = 0.07, 1.25, 4.0  # mil: the steps are small at each edge and grow with the distance
LIGHT, EMPTY = 299_792_458, 8.8541878e-12


def steps(points: list[float], low: float, high: float) -> np.ndarray:
    points = sorted(point for point in set(points) if low < point < high)

    def away(length: float) -> np.ndarray:
        """Steps that start at an edge."""
        result, step = [0.0], FINE
        while result[-1] < length:
            result.append(result[-1] + step)
            step = min(step * GROW, COARSE)
        return np.array(result) * (length / result[-1])

    lines = [low]
    for start, end in zip([low, *points], [*points, high]):
        if start in points and end in points:
            half = away((end - start) / 2)
            piece = np.concatenate([half, end - start - half[::-1][1:]])
        elif end in points:
            piece = end - start - away(end - start)[::-1]
        else:
            piece = away(end - start)
        lines += list(start + piece[1:])
    return np.array(lines)


def impedance(widths: list[float], space: float, thickness: float, z: float, layers: list[list[float]], covered: bool) -> float:
    total, height = sum(widths) + space * (len(widths) - 1), layers[-1][1]
    tracks, left = [], -total / 2
    for width in widths:
        tracks.append((left, left + width))
        left += width + space
    side = total / 2 + 8 * min(height, 12)
    ys = steps([edge for track in tracks for edge in track], -side, side)
    zs = steps([z, z + thickness, *(edge for layer in layers for edge in layer[:2])], 0, height)
    y_middle, z_middle, dy, dz = (ys[1:] + ys[:-1]) / 2, (zs[1:] + zs[:-1]) / 2, np.diff(ys), np.diff(zs)
    count, index = len(ys) * len(zs), np.arange(len(ys) * len(zs)).reshape(len(ys), len(zs))

    voltage, fixed = np.zeros(index.shape), np.zeros(index.shape, bool)
    fixed[:, 0] = True
    fixed[:, -1] = covered
    for number, (start, end) in enumerate(tracks):
        place = np.ix_((ys > start - 1e-9) & (ys < end + 1e-9), (zs > z - 1e-9) & (zs < z + thickness + 1e-9))
        fixed[place], voltage[place] = True, 1 - 2 * number  # a pair has +1 and -1
    voltage, fixed = voltage.ravel(), fixed.ravel()

    def capacitance(material: np.ndarray) -> float:
        up, across = np.zeros((len(ys), len(dz))), np.zeros((len(dy), len(zs)))
        for part in (np.s_[:-1], np.s_[1:]):
            up[part] += material * dy[:, None] / 2
            across[:, part] += material * dz / 2
        weights = np.concatenate([(up / dz).ravel(), (across / dy[:, None]).ravel()])
        one = np.concatenate([index[:, :-1].ravel(), index[:-1].ravel()])
        two = np.concatenate([index[:, 1:].ravel(), index[1:].ravel()])
        matrix = csr_matrix((np.concatenate([weights, weights, -weights, -weights]), (np.concatenate([one, two, one, two]), np.concatenate([one, two, two, one]))), (count, count))
        result = voltage.copy()
        result[~fixed] = spsolve(matrix[~fixed][:, ~fixed].tocsc(), -matrix[~fixed][:, fixed] @ voltage[fixed])
        return EMPTY * (result @ (matrix @ result)) / len(widths) ** 2

    air = np.ones((len(dy), len(dz)))
    board = air.copy()
    for low, high, permittivity, *mask in layers:
        columns = (z_middle > low) & (z_middle < high)
        rows = np.any([(y_middle > start - mask[0]) & (y_middle < end + mask[0]) for start, end in tracks], axis=0) if mask else np.ones(len(dy), bool)
        board[np.ix_(rows, columns)] = permittivity
    return 1 / (LIGHT * math.sqrt(capacitance(board) * capacitance(air)))


if __name__ == "__main__":
    json.dump([impedance(**case) for case in json.load(sys.stdin)], sys.stdout)

"""Level curves of z = f(x, y). Port of frontend/src/geometry/contours.ts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, nan
from typing import NamedTuple

from app.geometry.bivariate import compile_bivariate, sample_count

MAX_LEVELS = 10


class Sample(NamedTuple):
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class ContourCurve:
    level: float
    segments: list[tuple[float, float, float, float]]


@dataclass(frozen=True, slots=True)
class ContourData:
    dx: float
    dy: float
    curves: list[ContourCurve]


def check_resolution(resolution: int) -> None:
    if type(resolution) is not int or not 3 <= resolution <= 128:
        raise ValueError("invalid_resolution")


def sample_contours(definition: dict, resolution: int, levels: Sequence[float]) -> ContourData:
    check_resolution(resolution)
    if (
        not 1 <= len(levels) <= MAX_LEVELS
        or len(set(levels)) != len(levels)
        or not all(isfinite(level) for level in levels)
    ):
        raise ValueError("invalid_levels")
    evaluate = compile_bivariate(definition)
    xmin, xmax = definition["domain"]["x"]
    ymin, ymax = definition["domain"]["y"]
    dx = (xmax - xmin) / (resolution - 1)
    dy = (ymax - ymin) / (resolution - 1)
    n = 2 * resolution - 1
    sample_count(n, n)
    grid: list[Sample] = []
    for j in range(n):
        y = ymax if j == n - 1 else ymin + dy * (j / 2)
        for i in range(n):
            x = xmax if i == n - 1 else xmin + dx * (i / 2)
            z = evaluate(x, y)
            grid.append(Sample(x, y, nan if z is None else z))

    def crossing(a: Sample, b: Sample, level: float) -> Sample | None:
        """Bisect an edge. A sign change can be a pole, so require convergence in value."""

        lo, hi = (a, b) if a.z < b.z else (b, a)
        if not lo.z < level < hi.z:
            return None
        tolerance = 0.0
        for k in range(48):
            x = lo.x + (hi.x - lo.x) / 2
            y = lo.y + (hi.y - lo.y) / 2
            z = evaluate(x, y)
            if z is None:
                return None
            if k == 0:
                # Keep one extreme endpoint, e.g. next to a pole, from setting the scale.
                near, far = sorted((abs(lo.z - level), abs(hi.z - level)))
                tolerance = 1e-10 * max(near, min(far, abs(z - level)))
            if abs(z - level) <= tolerance:
                return Sample(x, y, z)
            if z < level:
                lo = Sample(x, y, z)
            else:
                hi = Sample(x, y, z)
        return None

    def trace(level: float) -> list[tuple[float, float, float, float]]:
        segments: list[tuple[float, float, float, float]] = []
        exact_edges: set[tuple[int, int]] = set()

        def triangle(i: int, j: int, k: int, c: Sample) -> None:
            a, b = grid[i], grid[j]
            low, high = min(a.z, b.z, c.z), max(a.z, b.z, c.z)
            if level < low or level > high or low == high:
                return
            hits: list[Sample] = []
            for p, q in ((a, b), (b, c), (c, a)):
                hit = p if p.z == level else crossing(p, q, level)
                if hit is not None:
                    hits.append(hit)
            if len(hits) != 2:
                return
            p, q = hits
            if p.x == q.x and p.y == q.y:
                return
            mid = evaluate(p.x + (q.x - p.x) / 2, p.y + (q.y - p.y) / 2)
            if mid is None or mid < low or mid > high:
                return
            # Grid-aligned contours are shared by both incident triangles.
            if level in (low, high):
                u = i if a.z == level else j
                v = k if c.z == level else j
                key = (min(u, v), max(u, v))
                if key in exact_edges:
                    return
                exact_edges.add(key)
            segments.append((p.x, p.y, q.x, q.y))

        for j in range(0, n - 2, 2):
            for i in range(0, n - 2, 2):
                a = j * n + i
                b, d = a + 2, a + 2 * n
                c, center = b + 2 * n, a + n + 1
                probes = (a, b, c, d, center, a + 1, b + n, d + 1, a + n)
                if not all(isfinite(grid[index].z) for index in probes):
                    continue
                pivot = grid[center]
                za, zb, zc, zd = grid[a].z, grid[b].z, grid[c].z, grid[d].z
                # In saddle cells the center can sit on the wrong branch, so probe the
                # stationary point of the bilinear interpolant instead.
                if (min(za, zc) > level > max(zb, zd)) or (max(za, zc) < level < min(zb, zd)):
                    cross = (za - zb) + (zc - zd)
                    if not isfinite(cross):
                        continue
                    x = grid[a].x + (grid[b].x - grid[a].x) * ((za - zd) / cross)
                    y = grid[a].y + (grid[d].y - grid[a].y) * ((za - zb) / cross)
                    z = evaluate(x, y)
                    if z is None:
                        continue
                    pivot = Sample(x, y, z)
                for start, end in ((a, b), (b, c), (c, d), (d, a)):
                    triangle(start, end, center, pivot)
        return segments

    return ContourData(dx, dy, [ContourCurve(level, trace(level)) for level in levels])

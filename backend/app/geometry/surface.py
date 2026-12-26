"""Sampled surface z = f(x, y). Port of frontend/src/geometry/surface.ts."""

from __future__ import annotations

from dataclasses import dataclass
from math import copysign, isfinite, nan

from app.geometry.bivariate import compile_bivariate, sample_count
from app.geometry.contours import check_resolution

Vertex = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class SurfaceData:
    """Quads in cyclic vertex order; cells touching undefined values or poles are omitted."""

    quads: list[tuple[Vertex, Vertex, Vertex, Vertex]]
    min_z: float
    max_z: float
    skipped_cells: int


def _sign(value: float) -> float:
    return 0.0 if value == 0 or value != value else copysign(1, value)


def _crosses_pole(a: float, mid: float, b: float, before: float | None, after: float | None) -> bool:
    """A simple pole reverses sign with a midpoint more extreme than its endpoint."""

    if _sign(a) * _sign(b) >= 0:
        return False
    # A second nearby zero crossing instead suggests a smooth local extremum.
    if before is not None and _sign(before) == _sign(b):
        return False
    if after is not None and _sign(after) == _sign(a):
        return False
    return mid < min(a, b) * 1.8 or mid > max(a, b) * 1.8


def sample_surface(definition: dict, resolution: int) -> SurfaceData:
    check_resolution(resolution)
    n = 2 * resolution - 1
    sample_count(n, n)
    evaluate = compile_bivariate(definition)

    def axis(name: str) -> list[float]:
        lo, hi = definition["domain"][name]
        return [hi if i == n - 1 else lo + (hi - lo) * (i / (n - 1)) for i in range(n)]

    xs, ys = axis("x"), axis("y")
    # Sample the half-step grid once so adjacent cells share edge probes.
    z = [[nan if (value := evaluate(x, y)) is None else value for x in xs] for y in ys]

    def probe(j: int, i: int) -> float | None:
        return z[j][i] if 0 <= j < n and 0 <= i < n else None

    quads = []
    skipped = 0
    for j in range(0, n - 2, 2):
        for i in range(0, n - 2, 2):
            cell = [z[j + v][i + u] for v in range(3) for u in range(3)]
            if not all(map(isfinite, cell)) or any(
                _crosses_pole(z[j + v][i], z[j + v][i + 1], z[j + v][i + 2], probe(j + v, i - 1), probe(j + v, i + 3))
                or _crosses_pole(z[j][i + v], z[j + 1][i + v], z[j + 2][i + v], probe(j - 1, i + v), probe(j + 3, i + v))
                for v in (0, 2)
            ):
                skipped += 1
                continue
            corners = ((j, i), (j, i + 2), (j + 2, i + 2), (j + 2, i))
            quads.append(tuple((xs[u], ys[v], z[v][u]) for v, u in corners))
    if not quads:
        raise ValueError("empty_surface")
    heights = [vertex[2] for quad in quads for vertex in quad]
    return SurfaceData(quads, min(heights), max(heights), skipped)

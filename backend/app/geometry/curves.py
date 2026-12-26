"""World-space polylines for curved values, shared by the SVG, PNG, and MCP viewers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import acosh, asinh, ceil, cos, cosh, hypot, pi, sin, sinh, sqrt

from app.geometry.engine import arc_angular_range
from app.geometry.function_expression import compile_function_expression
from app.geometry.models import (
    ArcValue,
    CentralConicValue,
    EvaluatedValue,
    FunctionValue,
    ParabolaValue,
)

XY = tuple[float, float]
Polyline = list[XY]

_CONIC_STEPS = 180
_FUNCTION_STEPS = 240
_REFINE_DEPTH = 12
_REFINE_BUDGET = 6000


@dataclass(frozen=True, slots=True)
class RenderBounds:
    min_x: float
    max_x: float
    min_y: float
    max_y: float


def curve_polylines(value: EvaluatedValue, bounds: RenderBounds) -> list[Polyline]:
    """Sample an arc, conic, or function and clip it to *bounds*.

    Returns an empty list for values that are not curves or lie out of view.
    """

    if isinstance(value, ArcValue):
        paths = [_arc(value)]
    elif isinstance(value, ParabolaValue):
        paths = [_parabola(value, _reach(value, bounds))]
    elif isinstance(value, CentralConicValue):
        paths = (
            [_ellipse(value)]
            if value.family == "ellipse"
            else _hyperbola(value, _reach(value, bounds))
        )
    elif isinstance(value, FunctionValue):
        paths = _function(compile_function_expression(value.expression), bounds)
    else:
        return []
    return [piece for path in paths for piece in _clip(path, bounds)]


def curve_extent(value: EvaluatedValue) -> Polyline:
    """Return representative points that automatic framing must keep visible."""

    if isinstance(value, ArcValue):
        return _arc(value)
    if isinstance(value, ParabolaValue):
        return _parabola(value, 4 * value.p)
    if isinstance(value, CentralConicValue):
        if value.family == "ellipse":
            return _ellipse(value)
        return [point for branch in _hyperbola(value, 2 * value.a) for point in branch]
    return []


def _arc(value: ArcValue) -> Polyline:
    start, sweep = arc_angular_range(value)
    steps = max(2, ceil(abs(sweep) / (pi / 90)))
    return [
        (
            value.center.x + value.radius * cos(start + sweep * i / steps),
            value.center.y + value.radius * sin(start + sweep * i / steps),
        )
        for i in range(steps + 1)
    ]


def _to_world(value: CentralConicValue | ParabolaValue, u: float, v: float) -> XY:
    return value.x + u * value.dx - v * value.dy, value.y + u * value.dy + v * value.dx


def _reach(value: CentralConicValue | ParabolaValue, bounds: RenderBounds) -> float:
    """Distance from the conic's origin to the farthest corner of the view."""

    return hypot(
        max(abs(bounds.min_x - value.x), abs(bounds.max_x - value.x)),
        max(abs(bounds.min_y - value.y), abs(bounds.max_y - value.y)),
    )


def _ellipse(value: CentralConicValue) -> Polyline:
    angles = (2 * pi * i / _CONIC_STEPS for i in range(_CONIC_STEPS + 1))
    return [_to_world(value, value.a * cos(t), value.b * sin(t)) for t in angles]


def _parabola(value: ParabolaValue, reach: float) -> Polyline:
    limit = min(reach, 2 * sqrt(value.p * reach))
    offsets = (limit * (2 * i / _CONIC_STEPS - 1) for i in range(_CONIC_STEPS + 1))
    return [_to_world(value, v * v / (4 * value.p), v) for v in offsets]


def _hyperbola(value: CentralConicValue, reach: float) -> list[Polyline]:
    if reach <= value.a:
        return []
    limit = min(acosh(reach / value.a), asinh(reach / value.b))
    params = [limit * (2 * i / _CONIC_STEPS - 1) for i in range(_CONIC_STEPS + 1)]
    return [
        [_to_world(value, side * value.a * cosh(t), value.b * sinh(t)) for t in params]
        for side in (-1, 1)
    ]


def _function(evaluate: Callable[[float], float | None], bounds: RenderBounds) -> list[Polyline]:
    """Sample adaptively, breaking the path at poles, jumps, and domain edges."""

    height = bounds.max_y - bounds.min_y
    budget = _REFINE_BUDGET
    paths: list[Polyline] = [[]]

    def visit(x0: float, y0: float | None, x1: float, y1: float | None, depth: int) -> None:
        """Append the path after (x0, y0) up to and including (x1, y1)."""

        nonlocal budget
        if y0 is None and y1 is None:
            return
        defined = y0 is not None and y1 is not None
        out_of_view = defined and (
            min(y0, y1) > bounds.max_y + height or max(y0, y1) < bounds.min_y - height
        )
        if not out_of_view and depth < _REFINE_DEPTH and budget > 0:
            budget -= 1
            xm = (x0 + x1) / 2
            ym = evaluate(xm)
            if not defined or ym is None or abs(ym - (y0 + y1) / 2) > height / 1000:
                visit(x0, y0, xm, ym, depth + 1)
                visit(xm, ym, x1, y1, depth + 1)
                return
        elif defined and depth == _REFINE_DEPTH and abs(y1 - y0) > height / 100:
            paths.append([])  # The jump survived refinement: a pole or a step.
        if y1 is None:
            paths.append([])
        else:
            paths[-1].append((x1, y1))

    width = bounds.max_x - bounds.min_x
    x0, y0 = bounds.min_x, evaluate(bounds.min_x)
    if y0 is not None:
        paths[-1].append((x0, y0))
    for i in range(1, _FUNCTION_STEPS + 1):
        x1 = bounds.min_x + width * i / _FUNCTION_STEPS
        y1 = evaluate(x1)
        visit(x0, y0, x1, y1, 0)
        x0, y0 = x1, y1
    return paths


def _clip(path: Polyline, bounds: RenderBounds) -> list[Polyline]:
    """Clip a polyline to the view, splitting it wherever it leaves."""

    pieces: list[Polyline] = []
    for start, end in zip(path, path[1:]):
        clipped = _clip_segment(start, end, bounds)
        if clipped is None:
            continue
        if pieces and pieces[-1][-1] == clipped[0]:
            pieces[-1].append(clipped[1])
        else:
            pieces.append(list(clipped))
    return pieces


def _clip_segment(start: XY, end: XY, bounds: RenderBounds) -> tuple[XY, XY] | None:
    """Liang-Barsky clipping; untouched endpoints are returned unchanged."""

    dx, dy = end[0] - start[0], end[1] - start[1]
    enter, leave = 0.0, 1.0
    for delta, room in (
        (-dx, start[0] - bounds.min_x),
        (dx, bounds.max_x - start[0]),
        (-dy, start[1] - bounds.min_y),
        (dy, bounds.max_y - start[1]),
    ):
        if delta == 0:
            if room < 0:
                return None
        elif delta < 0:
            enter = max(enter, room / delta)
        else:
            leave = min(leave, room / delta)
    if enter > leave:
        return None
    return (
        start if enter == 0 else (start[0] + enter * dx, start[1] + enter * dy),
        end if leave == 1 else (start[0] + leave * dx, start[1] + leave * dy),
    )

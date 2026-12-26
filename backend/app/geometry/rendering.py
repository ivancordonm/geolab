"""Canonical server-side rendering for GeoLab SVG and PNG exports."""

from __future__ import annotations

from dataclasses import dataclass, replace
from io import BytesIO
from math import ceil, cos, floor, hypot, log10, pi, sin
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

from app.agent.models import GraphObjectView, GraphView
from app.geometry.curves import RenderBounds, curve_extent, curve_polylines
from app.geometry.function_expression import compile_function_expression
from app.geometry.models import AngleMeasureDefinition, FunctionValue

WIDTH = 720
HEIGHT = 440
MARGIN = 34
LEGEND_X = 12
LEGEND_Y = 20
LEGEND_STEP = 16
_CURVE_TYPES = ("arc", "conic", "function")


@dataclass(frozen=True, slots=True)
class RenderTransform:
    bounds: RenderBounds
    scale: float
    center_x: float
    center_y: float

    def point(self, x: float, y: float) -> tuple[float, float]:
        return (
            WIDTH / 2 + (x - self.center_x) * self.scale,
            HEIGHT / 2 - (y - self.center_y) * self.scale,
        )


@dataclass(frozen=True, slots=True)
class _Stroke:
    color: str
    width: float
    dash: tuple[float, float] | None  # Drawn and skipped lengths, in pixels.

    @property
    def svg(self) -> str:
        attributes = f'stroke="{_attribute(self.color)}" stroke-width="{self.width:g}"'
        if self.dash is not None:
            attributes += f' stroke-dasharray="{self.dash[0]:g} {self.dash[1]:g}"'
        if self.dash == _DASHES["dotted"]:
            attributes += ' stroke-linecap="round"'
        return attributes

    @property
    def pixels(self) -> int:
        return max(1, int(self.width))

    def draw(self, draw: ImageDraw.ImageDraw, path: list[tuple[float, float]]) -> None:
        """Draw a polyline; Pillow has no dash support, so walk it by arc length."""

        if self.dash is None:
            draw.line(path, fill=self.color, width=self.pixels, joint="curve")
            return
        on, off = self.dash
        travelled = 0.0
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            length = hypot(x1 - x0, y1 - y0)
            position = 0.0
            while position < length:
                phase = (travelled + position) % (on + off)
                drawing = phase < on
                # The minimum step guarantees progress despite rounding at phase changes.
                end = min(length, position + max((on if drawing else on + off) - phase, 1e-3))
                if drawing:
                    a, b = position / length, end / length
                    start = (x0 + a * (x1 - x0), y0 + a * (y1 - y0))
                    stop = (x0 + b * (x1 - x0), y0 + b * (y1 - y0))
                    if on < 1:
                        r = max(1.0, self.width / 2)
                        draw.ellipse((start[0] - r, start[1] - r, start[0] + r, start[1] + r), fill=self.color)
                    else:
                        draw.line([start, stop], fill=self.color, width=self.pixels)
                position = end
            travelled += length


# Same patterns as frontend/src/components/geometry/dashAttrs.ts.
_DASHES = {"dashed": (10.0, 6.0), "dotted": (0.5, 7.0)}


def _stroke(item: GraphObjectView) -> _Stroke:
    style = item.object.style
    return _Stroke(
        color=(style and style.color) or "#2563eb",
        width=(style and style.stroke_width) or 2.25,
        dash=_DASHES.get((style and style.stroke_dash) or "solid"),
    )


def _attribute(value: str) -> str:
    return escape(value, {'"': "&quot;"})


def render_graph_svg(graph: GraphView) -> str:
    """Render a validated graph as a self-contained SVG document."""

    transform = _transform(graph)
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        'role="img" aria-label="GeoLab geometric construction">',
        '<rect width="100%" height="100%" fill="#fbfcfe"/>',
    ]
    elements.extend(_svg_grid(transform))
    labels: list[tuple[float, float, str, str]] = []
    for item in graph.objects:
        if not item.object.visible or item.value.type == "undefined":
            continue
        stroke = _stroke(item)
        color = stroke.color
        value = item.value
        if value.type == "line":
            endpoints = _line_endpoints(value.a, value.b, value.c, transform.bounds)
            if endpoints is not None:
                (x1, y1), (x2, y2) = endpoints
                sx1, sy1 = transform.point(x1, y1)
                sx2, sy2 = transform.point(x2, y2)
                elements.append(
                    f'<line x1="{sx1:.3f}" y1="{sy1:.3f}" x2="{sx2:.3f}" y2="{sy2:.3f}" {stroke.svg}/>'
                )
        elif value.type == "segment":
            x1, y1 = transform.point(value.start.x, value.start.y)
            x2, y2 = transform.point(value.end.x, value.end.y)
            elements.append(
                f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" {stroke.svg}/>'
            )
        elif value.type == "circle":
            cx, cy = transform.point(value.center.x, value.center.y)
            elements.append(
                f'<circle cx="{cx:.3f}" cy="{cy:.3f}" r="{value.radius * transform.scale:.3f}" '
                f'fill="none" {stroke.svg}/>'
            )
        elif value.type == "polygon":
            screen_pts = [transform.point(v.x, v.y) for v in value.vertices]
            points_str = " ".join(f"{x:.3f},{y:.3f}" for x, y in screen_pts)
            elements.append(
                f'<polygon points="{points_str}" '
                f'fill="{_attribute(color)}" fill-opacity="0.15" '
                f'{stroke.svg} stroke-linejoin="round"/>'
            )
        elif value.type == "point":
            x, y = transform.point(value.x, value.y)
            labels.append((x, y, item.object.label, color))
        elif value.type in _CURVE_TYPES:
            for path in curve_polylines(value, transform.bounds):
                points_str = " ".join(
                    f"{x:.3f},{y:.3f}" for x, y in (transform.point(*point) for point in path)
                )
                elements.append(
                    f'<polyline points="{points_str}" fill="none" {stroke.svg} '
                    'stroke-linejoin="round"/>'
                )
    for x, y, label, color in labels:
        elements.append(
            f'<circle cx="{x:.3f}" cy="{y:.3f}" r="5" fill="{_attribute(color)}" '
            'stroke="#fff" stroke-width="1.5"/>'
        )
        elements.append(
            f'<text x="{x + 8:.3f}" y="{y - 8:.3f}" fill="#172033" font-size="12" '
            f'font-family="system-ui,sans-serif" font-weight="650">{escape(label)}</text>'
        )
    for index, text in enumerate(_scalar_texts(graph)):
        elements.append(
            f'<text x="{LEGEND_X}" y="{LEGEND_Y + index * LEGEND_STEP}" fill="#172033" '
            f'font-size="12" font-family="system-ui,sans-serif">{escape(text)}</text>'
        )
    elements.append("</svg>")
    return "".join(elements)


def render_graph_png(graph: GraphView) -> bytes:
    """Render the same canonical scene as an inline PNG."""

    transform = _transform(graph)
    image = Image.new("RGB", (WIDTH, HEIGHT), "#fbfcfe")
    draw = ImageDraw.Draw(image)
    _draw_grid(draw, transform)
    points: list[tuple[float, float, str, str]] = []
    for item in graph.objects:
        if not item.object.visible or item.value.type == "undefined":
            continue
        stroke = _stroke(item)
        color = stroke.color
        value = item.value
        if value.type == "line":
            endpoints = _line_endpoints(value.a, value.b, value.c, transform.bounds)
            if endpoints is not None:
                stroke.draw(draw, [transform.point(*endpoints[0]), transform.point(*endpoints[1])])
        elif value.type == "segment":
            stroke.draw(
                draw,
                [transform.point(value.start.x, value.start.y), transform.point(value.end.x, value.end.y)],
            )
        elif value.type == "circle":
            cx, cy = transform.point(value.center.x, value.center.y)
            radius = value.radius * transform.scale
            if stroke.dash is None:
                box = (cx - radius, cy - radius, cx + radius, cy + radius)
                draw.ellipse(box, outline=color, width=stroke.pixels)
            else:
                turn = [2 * pi * i / 360 for i in range(361)]
                stroke.draw(draw, [(cx + radius * cos(t), cy + radius * sin(t)) for t in turn])
        elif value.type == "polygon":
            screen_pts = [transform.point(v.x, v.y) for v in value.vertices]
            if len(screen_pts) >= 2:
                stroke.draw(draw, [*screen_pts, screen_pts[0]])
        elif value.type == "point":
            x, y = transform.point(value.x, value.y)
            points.append((x, y, item.object.label, color))
        elif value.type in _CURVE_TYPES:
            for path in curve_polylines(value, transform.bounds):
                stroke.draw(draw, [transform.point(*point) for point in path])
    font = ImageFont.load_default()
    for x, y, label, color in points:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline="white", width=1)
        draw.text((x + 8, y - 14), label, fill="#172033", font=font)
    for index, text in enumerate(_scalar_texts(graph)):
        draw.text((LEGEND_X, LEGEND_Y - 10 + index * LEGEND_STEP), text, fill="#172033", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def render_scene(graph: GraphView) -> dict[str, object]:
    """Return the framing and sampled curves a viewer needs to draw *graph* itself."""

    bounds = _bounds(graph)
    return {
        "bounds": {
            "minX": bounds.min_x,
            "maxX": bounds.max_x,
            "minY": bounds.min_y,
            "maxY": bounds.max_y,
        },
        "curves": {
            item.object.id: curve_polylines(item.value, bounds)
            for item in graph.objects
            if item.object.visible and item.value.type in _CURVE_TYPES
        },
    }


def _scalar_texts(graph: GraphView) -> list[str]:
    """Measures and sliders have no position of their own, so they form a legend."""

    return [_scalar_text(item) for item in graph.objects if item.object.visible and item.value.type == "scalar"]


def _scalar_text(item: GraphObjectView) -> str:
    unit = "°" if isinstance(item.object.definition, AngleMeasureDefinition) else ""
    return f"{item.object.label} = {item.value.value:.6g}{unit}"


def _transform(graph: GraphView) -> RenderTransform:
    bounds = _bounds(graph)
    scale = min(
        (WIDTH - 2 * MARGIN) / (bounds.max_x - bounds.min_x),
        (HEIGHT - 2 * MARGIN) / (bounds.max_y - bounds.min_y),
    )
    return RenderTransform(
        bounds=bounds,
        scale=scale,
        center_x=(bounds.min_x + bounds.max_x) / 2,
        center_y=(bounds.min_y + bounds.max_y) / 2,
    )


def _bounds(graph: GraphView) -> RenderBounds:
    xs: list[float] = []
    ys: list[float] = []
    for item in graph.objects:
        if not item.object.visible or item.value.type == "undefined":
            continue
        value = item.value
        if value.type == "point":
            xs.append(value.x)
            ys.append(value.y)
        elif value.type == "segment":
            xs.extend((value.start.x, value.end.x))
            ys.extend((value.start.y, value.end.y))
        elif value.type == "circle":
            xs.extend((value.center.x - value.radius, value.center.x + value.radius))
            ys.extend((value.center.y - value.radius, value.center.y + value.radius))
        elif value.type == "polygon":
            for v in value.vertices:
                xs.append(v.x)
                ys.append(v.y)
        for x, y in curve_extent(value):
            xs.append(x)
            ys.append(y)
    functions = [
        item.value
        for item in graph.objects
        if item.object.visible and isinstance(item.value, FunctionValue)
    ]
    if not xs:
        return _show_functions(RenderBounds(-5, 5, -4, 4), functions, recenter=True)
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    if max_x - min_x < 2:
        min_x -= 1
        max_x += 1
    if max_y - min_y < 2:
        min_y -= 1
        max_y += 1
    padding = max(max_x - min_x, max_y - min_y) * 0.16
    return _show_functions(
        RenderBounds(min_x - padding, max_x + padding, min_y - padding, max_y + padding),
        functions,
        recenter=False,
    )


def _show_functions(
    bounds: RenderBounds, functions: list[FunctionValue], *, recenter: bool
) -> RenderBounds:
    """Move or grow the vertical range when a graph would be entirely out of view."""

    for index, value in enumerate(functions):
        if curve_polylines(value, bounds):
            continue
        evaluate = compile_function_expression(value.expression)
        step = (bounds.max_x - bounds.min_x) / 64
        samples = sorted(
            y for i in range(65) if (y := evaluate(bounds.min_x + i * step)) is not None
        )
        if not samples:
            continue
        middle = samples[len(samples) // 2]
        if recenter and index == 0:
            bounds = replace(bounds, min_y=middle - 4, max_y=middle + 4)
        else:
            bounds = replace(
                bounds, min_y=min(bounds.min_y, middle - 1), max_y=max(bounds.max_y, middle + 1)
            )
    return bounds


def _line_endpoints(
    a: float,
    b: float,
    c: float,
    bounds: RenderBounds,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    candidates: list[tuple[float, float]] = []

    def add(x: float, y: float) -> None:
        if (
            bounds.min_x - 1e-7 <= x <= bounds.max_x + 1e-7
            and bounds.min_y - 1e-7 <= y <= bounds.max_y + 1e-7
            and all(abs(px - x) > 1e-7 or abs(py - y) > 1e-7 for px, py in candidates)
        ):
            candidates.append((x, y))

    if abs(b) > 1e-12:
        add(bounds.min_x, -(a * bounds.min_x + c) / b)
        add(bounds.max_x, -(a * bounds.max_x + c) / b)
    if abs(a) > 1e-12:
        add(-(b * bounds.min_y + c) / a, bounds.min_y)
        add(-(b * bounds.max_y + c) / a, bounds.max_y)
    return (candidates[0], candidates[1]) if len(candidates) >= 2 else None


def _grid_step(transform: RenderTransform) -> float:
    raw = 70 / transform.scale
    power = 10 ** floor(log10(raw))
    return next(candidate * power for candidate in (1, 2, 5, 10) if candidate * power >= raw)


def _svg_grid(transform: RenderTransform) -> list[str]:
    elements: list[str] = []
    step = _grid_step(transform)
    x = ceil(transform.bounds.min_x / step) * step
    while x <= transform.bounds.max_x:
        sx, _ = transform.point(x, 0)
        elements.append(_svg_line(sx, MARGIN, sx, HEIGHT - MARGIN, "#a8b0c0" if abs(x) < 1e-9 else "#e8ebf1", 1.25 if abs(x) < 1e-9 else 1))
        x += step
    y = ceil(transform.bounds.min_y / step) * step
    while y <= transform.bounds.max_y:
        _, sy = transform.point(0, y)
        elements.append(_svg_line(MARGIN, sy, WIDTH - MARGIN, sy, "#a8b0c0" if abs(y) < 1e-9 else "#e8ebf1", 1.25 if abs(y) < 1e-9 else 1))
        y += step
    return elements


def _draw_grid(draw: ImageDraw.ImageDraw, transform: RenderTransform) -> None:
    step = _grid_step(transform)
    x = ceil(transform.bounds.min_x / step) * step
    while x <= transform.bounds.max_x:
        sx, _ = transform.point(x, 0)
        draw.line((sx, MARGIN, sx, HEIGHT - MARGIN), fill="#a8b0c0" if abs(x) < 1e-9 else "#e8ebf1", width=1)
        x += step
    y = ceil(transform.bounds.min_y / step) * step
    while y <= transform.bounds.max_y:
        _, sy = transform.point(0, y)
        draw.line((MARGIN, sy, WIDTH - MARGIN, sy), fill="#a8b0c0" if abs(y) < 1e-9 else "#e8ebf1", width=1)
        y += step


def _svg_line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: str,
    width: float,
) -> str:
    return (
        f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" '
        f'stroke="{color}" stroke-width="{width}"/>'
    )

"""Static PNG views of surfaces, solids, and contour plots."""

from __future__ import annotations

from io import BytesIO
from math import cos, isfinite, pi, radians, sin, sqrt

from PIL import Image, ImageDraw, ImageFont

from app.geometry.contours import ContourData
from app.geometry.solid import measure_solid
from app.geometry.surface import SurfaceData, Vertex

WIDTH = 720
HEIGHT = 520
_SCALE = 2  # Supersampling factor for antialiasing.
_BACKGROUND = "#fbfcfe"
_TEXT = "#172033"
_AXIS = "#a8b0c0"
_BLUE, _TEAL, _GOLD = (46, 84, 196), (26, 158, 147), (245, 176, 65)
_SOLID = (13, 148, 136)
_LIGHT = (0.35, -0.45, 0.82)  # Unit vector towards the light.
RGB = tuple[int, int, int]


def _mix(low: RGB, high: RGB, t: float) -> RGB:
    return tuple(round(a + (b - a) * t) for a, b in zip(low, high))  # type: ignore[return-value]


def _gradient(t: float) -> RGB:
    return _mix(_BLUE, _TEAL, 2 * t) if t < 0.5 else _mix(_TEAL, _GOLD, 2 * t - 1)


def _unit(value: float, low: float, high: float) -> float:
    if low == high:
        return 0.5
    # Finite endpoints can still have a difference that overflows.
    span = high - low
    return (value - low) / span if isfinite(span) else (value / 2 - low / 2) / (high / 2 - low / 2)


class _Camera:
    """Orthographic view of a scene centered at the origin."""

    def __init__(self, azimuth: float, elevation: float, radius: float) -> None:
        self._az, self._el = radians(azimuth), radians(elevation)
        self._zoom = 0.44 * HEIGHT * _SCALE / radius
        # Unit vector from the scene towards the viewer.
        self.towards = (
            cos(self._el) * cos(self._az),
            cos(self._el) * sin(self._az),
            sin(self._el),
        )

    def project(self, point: Vertex) -> tuple[float, float]:
        x, y, z = point
        right = -sin(self._az) * x + cos(self._az) * y
        up = cos(self._el) * z - sin(self._el) * (cos(self._az) * x + sin(self._az) * y)
        return (
            WIDTH * _SCALE / 2 + right * self._zoom,
            HEIGHT * _SCALE / 2 - up * self._zoom,
        )

    def depth(self, point: Vertex) -> float:
        return _dot(point, self.towards)


def _dot(a: Vertex, b: Vertex) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _normal(face: list[Vertex]) -> Vertex:
    """Newell's method: robust when a quad degenerates into a triangle."""

    x = y = z = 0.0
    for (ax, ay, az), (bx, by, bz) in zip(face, face[1:] + face[:1]):
        x += (ay - by) * (az + bz)
        y += (az - bz) * (ax + bx)
        z += (ax - bx) * (ay + by)
    length = sqrt(x * x + y * y + z * z) or 1.0
    return x / length, y / length, z / length


def _shade(color: RGB, normal: Vertex) -> RGB:
    strength = 0.72 + 0.34 * _dot(normal, _LIGHT)
    return tuple(min(255, round(channel * strength)) for channel in color)  # type: ignore[return-value]


def _canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (WIDTH * _SCALE, HEIGHT * _SCALE), _BACKGROUND)
    return image, ImageDraw.Draw(image)


def _finish(image: Image.Image, captions: list[str]) -> bytes:
    image = image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    for index, caption in enumerate(captions):
        draw.text((12, 10 + 16 * index), caption, fill=_TEXT, font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _label(draw: ImageDraw.ImageDraw, at: tuple[float, float], text: str, anchor: str = "mm") -> None:
    draw.text(at, text, fill=_TEXT, font=ImageFont.load_default(12 * _SCALE), anchor=anchor)


def render_surface_png(
    surface: SurfaceData, definition: dict, azimuth: float = -60, elevation: float = 30
) -> bytes:
    """Draw the surface in its domain box, each axis scaled to fill it."""

    (x0, x1), (y0, y1) = definition["domain"]["x"], definition["domain"]["y"]
    top = 0.65

    def place(vertex: Vertex) -> Vertex:
        x, y, z = vertex
        return (
            2 * _unit(x, x0, x1) - 1,
            2 * _unit(y, y0, y1) - 1,
            top * (2 * _unit(z, surface.min_z, surface.max_z) - 1),
        )

    camera = _Camera(azimuth, elevation, 1.6)
    image, draw = _canvas()
    corners = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    base = [(x, y, -top) for x, y in corners]
    draw.polygon([camera.project(p) for p in base], outline=_AXIS, width=_SCALE)
    # The vertical axis goes on the leftmost corner, where the surface cannot hide it.
    ax, ay = min(corners, key=lambda c: camera.project((*c, -top))[0])
    draw.line([camera.project((ax, ay, -top)), camera.project((ax, ay, top))], fill=_AXIS, width=_SCALE)

    faces = []
    for quad in surface.quads:
        placed = [place(vertex) for vertex in quad]
        height = sum(_unit(v[2], surface.min_z, surface.max_z) for v in quad) / 4
        depth = sum(camera.depth(vertex) for vertex in placed) / 4
        faces.append((depth, placed, _gradient(height)))
    for _, placed, color in sorted(faces, key=lambda face: face[0]):
        fill = _shade(color, _normal(placed))  # Quads run counterclockwise, so normals face up.
        draw.polygon([camera.project(v) for v in placed], fill=fill, outline=_mix(fill, (0, 0, 0), 0.18))

    # Label the two base edges nearest to the viewer.
    near_y = max((-1, 1), key=lambda y: camera.depth((0, y, 0)))
    near_x = max((-1, 1), key=lambda x: camera.depth((x, 0, 0)))
    for x, text in ((-0.92, f"{x0:g}"), (0, "x"), (0.92, f"{x1:g}")):
        _label(draw, camera.project((x, near_y * 1.13, -top)), text)
    for y, text in ((-0.92, f"{y0:g}"), (0, "y"), (0.92, f"{y1:g}")):
        _label(draw, camera.project((near_x * 1.13, y, -top)), text)
    for z, value in ((-top, surface.min_z), (top, surface.max_z)):
        px, py = camera.project((ax, ay, z))
        _label(draw, (px - 6 * _SCALE, py), f"{value:.4g}", "rm")
    return _finish(image, [f"z = {definition['expression']}"])


def _solid_faces(solid: dict) -> list[list[Vertex]]:
    """Convex faces of a solid centered at the origin, longest dimension scaled to 2."""

    if solid["kind"] == "prism":
        sizes = solid["width"], solid["depth"], solid["height"]
        longest = max(sizes)
        w, d, h = (size / longest for size in sizes)
        bottom = [(-w, -d, -h), (w, -d, -h), (w, d, -h), (-w, d, -h)]
        up = [(x, y, h) for x, y, _ in bottom]
        sides = [[bottom[i], bottom[i - 1], up[i - 1], up[i]] for i in range(4)]
        return [bottom, up, *sides]

    turns = 48
    angles = [2 * pi * i / turns for i in range(turns)]
    height = solid.get("height", 0)
    longest = max(2 * solid["radius"], height)
    r, h = 2 * solid["radius"] / longest, height / longest
    if solid["kind"] == "sphere":
        profile = [(r * sin(pi * k / 24), -r * cos(pi * k / 24)) for k in range(25)]
    else:
        profile = [(r, -h), (0.0 if solid["kind"] == "cone" else r, h)]
    rings = [[(radius * cos(t), radius * sin(t), z) for t in angles] for radius, z in profile]
    faces = [
        [low[i - 1], low[i], high[i], high[i - 1]]
        for low, high in zip(rings, rings[1:])
        for i in range(turns)
    ]
    caps = [ring for ring, (radius, _) in zip((rings[0], rings[-1]), (profile[0], profile[-1])) if radius > 1e-9]
    return faces + caps


def render_solid_png(solid: dict, azimuth: float = -60, elevation: float = 25) -> bytes:
    """Draw a closed solid with its dimensions, surface area, and volume."""

    measures = measure_solid(solid)
    camera = _Camera(azimuth, elevation, 1.75 if solid["kind"] == "prism" else 1.45)
    image, draw = _canvas()
    # The solids are convex, so the faces turned towards the viewer never overlap.
    for face in _solid_faces(solid):
        normal = _normal(face)
        center = tuple(sum(axis) / len(face) for axis in zip(*face))
        if _dot(normal, center) < 0:  # type: ignore[arg-type]
            normal = -normal[0], -normal[1], -normal[2]
        if _dot(normal, camera.towards) <= 0:
            continue
        fill = _shade(_SOLID, normal)
        edge = _mix(fill, (0, 0, 0), 0.4) if solid["kind"] == "prism" else fill
        draw.polygon([camera.project(v) for v in face], fill=fill, outline=edge, width=_SCALE)
    dimensions = ", ".join(f"{key} = {value:g}" for key, value in solid.items() if key != "kind")
    return _finish(
        image,
        [
            f"{solid['kind']}: {dimensions}",
            f"area = {measures['area']:.6g}",
            f"volume = {measures['volume']:.6g}",
        ],
    )


def render_contours_png(contours: ContourData, definition: dict) -> bytes:
    """Draw level curves on the xy-plane with one color and legend entry per level."""

    (x0, x1), (y0, y1) = definition["domain"]["x"], definition["domain"]["y"]
    left, right, top, bottom = 70, WIDTH - 130, 40, HEIGHT - 45
    zoom = min((right - left) / (x1 - x0), (bottom - top) / (y1 - y0))
    # Keep circles round unless the domain is so elongated that it would be unreadable.
    zoom_x = zoom_y = zoom
    if zoom * (x1 - x0) < 80 or zoom * (y1 - y0) < 80:
        zoom_x, zoom_y = (right - left) / (x1 - x0), (bottom - top) / (y1 - y0)
    left += (right - left - zoom_x * (x1 - x0)) / 2
    top += (bottom - top - zoom_y * (y1 - y0)) / 2
    right, bottom = left + zoom_x * (x1 - x0), top + zoom_y * (y1 - y0)

    def place(x: float, y: float) -> tuple[float, float]:
        return (left + (x - x0) * zoom_x) * _SCALE, (bottom - (y - y0) * zoom_y) * _SCALE

    image, draw = _canvas()
    if x0 < 0 < x1:
        draw.line([place(0, y0), place(0, y1)], fill="#e0e4ec", width=_SCALE)
    if y0 < 0 < y1:
        draw.line([place(x0, 0), place(x1, 0)], fill="#e0e4ec", width=_SCALE)
    draw.rectangle([left * _SCALE, top * _SCALE, right * _SCALE, bottom * _SCALE], outline=_AXIS, width=_SCALE)
    ordered = sorted(contours.curves, key=lambda curve: curve.level)
    for index, curve in enumerate(ordered):
        color = _gradient(index / (len(ordered) - 1) if len(ordered) > 1 else 0.5)
        for ax, ay, bx, by in curve.segments:
            draw.line([place(ax, ay), place(bx, by)], fill=color, width=2 * _SCALE)
        legend_y = (50 + 20 * index) * _SCALE
        draw.line([((WIDTH - 118) * _SCALE, legend_y), ((WIDTH - 98) * _SCALE, legend_y)], fill=color, width=3 * _SCALE)
        note = "" if curve.segments else " (none)"
        _label(draw, ((WIDTH - 92) * _SCALE, legend_y), f"{curve.level:g}{note}", "lm")
    for x, anchor in ((x0, "lm"), (x1, "rm")):
        _label(draw, (place(x, y0)[0], (bottom + 14) * _SCALE), f"{x:g}", anchor)
    for y in (y0, y1):
        _label(draw, ((left - 8) * _SCALE, place(x0, y)[1]), f"{y:g}", "rm")
    _label(draw, ((left + right) / 2 * _SCALE, (bottom + 14) * _SCALE), "x")
    _label(draw, ((left - 8) * _SCALE, (top + bottom) / 2 * _SCALE), "y", "rm")
    return _finish(image, [f"z = {definition['expression']}"])

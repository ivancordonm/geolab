"""Stateless MCP adapter exposing deterministic GeoLab geometry tools."""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import (
    CallToolResult,
    EmbeddedResource,
    ImageContent,
    TextContent,
    TextResourceContents,
    ToolAnnotations,
)

from pydantic import Field, WithJsonSchema

from app.agent.tools import (
    create_geometry_tool_registry,
    graph_view_from_access_map,
    undefined_objects_from_access_map,
)
from app.geometry.bivariate import compile_bivariate
from app.geometry.contours import sample_contours
from app.geometry.models import Coordinate, GeometryDocument, GeometryViewport, StrokeDash
from app.geometry.rendering import render_graph_png, render_graph_svg, render_scene
from app.geometry.rendering3d import (
    render_contours_png,
    render_solid_png,
    render_surface_png,
)
from app.geometry.solid import measure_solid as measure_geometry_solid
from app.geometry.surface import sample_surface
from app.geometry.script import evaluate_script as evaluate_geometry_script
from app.geometry.workspace import GeometryWorkspace
from app.mcp_widget import (
    GEOMETRY_SCENE_META_KEY,
    GEOMETRY_WIDGET_HTML,
    GEOMETRY_WIDGET_MIME_TYPE,
    GEOMETRY_WIDGET_URI,
)

mcp = FastMCP(
    "GeoLab",
    instructions=(
        "GeoLab is a deterministic Euclidean geometry engine. Every creation tool is stateless: "
        "pass document=null to start, then pass the exact returned document to the next tool. "
        "Never calculate derived intersection coordinates manually; use the explicit intersection "
        "tools. evaluate_script builds a whole construction in one call and lists every command. "
        "To modify a figure, prefer the move, update, and delete tools over rebuilding it. Surfaces "
        "z = f(x, y), their contours, and solids are standalone: they are not part of a document. "
        "Validate the final document, then always call render_current_graph when the user "
        "asks to show, draw, display, or visualize the figure."
    ),
    website_url="https://geolab-seven.vercel.app",
    host="0.0.0.0",
    json_response=True,
    stateless_http=True,
    streamable_http_path="/mcp",
)

READ_ONLY = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)
CREATE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=False,
)
UPDATE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)
DELETE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True,
    idempotentHint=False,
    openWorldHint=False,
)
REPLACE_GRAPH = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True,
    idempotentHint=True,
    openWorldHint=False,
)
# The full document schema weighs ~38 KB and would be repeated in every tool. Clients only
# pass documents through, so advertise the outline; Pydantic still validates everything.
_DOCUMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": "GeoLab document, exactly as returned by the previous tool call.",
    "properties": {
        "schemaVersion": {"const": 1},
        "id": {"type": "string"},
        "title": {"type": "string"},
        "objects": {"type": "array", "items": {"type": "object"}},
    },
    "required": ["id", "title", "objects"],
}
Document = Annotated[GeometryDocument, WithJsonSchema(_DOCUMENT_SCHEMA)]
OptionalDocument = Annotated[
    GeometryDocument | None,
    WithJsonSchema({"anyOf": [_DOCUMENT_SCHEMA, {"type": "null"}]}),
]

SCRIPT_REFERENCE = """\
Evaluate a complete deterministic script and return its document without rendering it.

One statement per line: name = Command(args). Define names before using them. Point
arguments also accept inline coordinates such as (1, 2). `#` starts a comment.

Commands:
Point(x, y) | Point(line, segment, circle or arc)
Line(P, Q) | Segment(P, Q) | Midpoint(P, Q) | Arc(start, mid, end)
Circle(center, point) | Circle(center, slider) | Circumcircle(P, Q, R)
ParallelLine(P, line) | PerpendicularLine(P, line)
PerpendicularBisector(P, Q) | AngleBisector(armA, vertex, armB)
Intersection(lineA, lineB)
Intersection(line, circle, first|second|left|right)
Intersection(circleA, circleB, upper|lower|left|right)
Intersection(line, conic, 1|2)
IntersectionLL(lineA, lineB) | IntersectionLC(line, circle, 1|2) | IntersectionCC(circleA, circleB, 1|2)
Tangent(P, circle, first|second|left|right)
Polygon(P, Q, R, ...) | Polygon(P, Q, sides) for a regular polygon
VectorPolygon(anchor, (dx1, dy1), (dx2, dy2), ...) | Vertex(polygon, index from 0)
Reflection(object, line or point) | Translation(object, from, to)
Rotation(object, center, degrees) | Homothety(center, object, ratio or point)
Inversion(object, circle)
Ellipse(x, y, a, b, degrees) | Ellipse(focusA, focusB, P)
Hyperbola(x, y, a, b, degrees) | Hyperbola(focusA, focusB, P)
Parabola(x, y, p, degrees) | Parabola(focus, directrixLine)
Focus(conic, 1|2) | Axis(conic, 1|2) | Directrix(conic, 1|2)
Function(expression in x)
Slider(min, max, value, step)
Distance(P, Q) | Angle(P, vertex, Q) | Area(polygon) | Slope(line)
"""

WIDGET_META = {"ui": {"resourceUri": GEOMETRY_WIDGET_URI}}


@mcp.resource(
    GEOMETRY_WIDGET_URI,
    name="GeoLab geometry viewer",
    title="GeoLab geometry viewer",
    description="SVG rendering of a validated GeoLab construction.",
    mime_type=GEOMETRY_WIDGET_MIME_TYPE,
    meta={"ui": {"prefersBorder": True, "domain": "https://geolab-seven.vercel.app", "csp": {"connectDomains": [], "resourceDomains": []}}},
)
def geometry_widget() -> str:
    return GEOMETRY_WIDGET_HTML


def _new_document() -> GeometryDocument:
    return GeometryDocument(
        id="chatgpt_construction",
        title="ChatGPT construction",
        objects=[],
        viewport=GeometryViewport(),
    )


def _workspace(document: GeometryDocument | None) -> GeometryWorkspace:
    return GeometryWorkspace(document or _new_document())


def _mutate(
    document: GeometryDocument | None,
    tool_name: str,
    arguments: dict[str, object],
) -> dict[str, Any]:
    workspace = _workspace(document)
    registry = create_geometry_tool_registry(workspace)
    _, output = registry.execute(tool_name, arguments)
    return {
        **output.model_dump(by_alias=True),
        "document": workspace.document_snapshot().model_dump(by_alias=True),
    }


@mcp.tool(annotations=CREATE)
def create_point(
    object_id: str,
    x: float,
    y: float,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a free point. Pass the returned document to the next construction tool."""

    return _mutate(document, "create_point", {"objectId": object_id, "label": label, "x": x, "y": y})


@mcp.tool(annotations=CREATE)
def create_line(
    object_id: str,
    point_a: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a line through two points in the supplied document."""

    return _mutate(document, "create_line", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_segment(
    object_id: str,
    point_a: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a segment between two points in the supplied document."""

    return _mutate(document, "create_segment", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_circle(
    object_id: str,
    center: str,
    point: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a circle centered at one point and passing through another."""

    return _mutate(document, "create_circle", {"objectId": object_id, "label": label, "center": center, "point": point})


@mcp.tool(annotations=CREATE)
def create_midpoint(
    object_id: str,
    point_a: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the midpoint of two points without calculating coordinates manually."""

    return _mutate(document, "create_midpoint", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_parallel_line(
    object_id: str,
    point: str,
    line: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a line through a point parallel to an existing line."""

    return _mutate(document, "create_parallel_line", {"objectId": object_id, "label": label, "point": point, "line": line})


@mcp.tool(annotations=CREATE)
def create_perpendicular_line(
    object_id: str,
    point: str,
    line: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a line through a point perpendicular to an existing line."""

    return _mutate(document, "create_perpendicular_line", {"objectId": object_id, "label": label, "point": point, "line": line})


@mcp.tool(annotations=CREATE)
def create_line_line_intersection(
    object_id: str,
    line_a: str,
    line_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the exact intersection point of two lines; never approximate its coordinates."""

    return _mutate(document, "create_line_line_intersection", {"objectId": object_id, "label": label, "lineA": line_a, "lineB": line_b})


@mcp.tool(annotations=CREATE)
def create_circle_line_intersection(
    object_id: str,
    circle: str,
    line: str,
    selector: Literal["first", "second", "left", "right"],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create one exact circle-line intersection selected by first, second, left, or right."""

    return _mutate(document, "create_circle_line_intersection", {"objectId": object_id, "label": label, "circle": circle, "line": line, "selector": selector})


@mcp.tool(annotations=CREATE)
def create_tangent(
    object_id: str,
    point: str,
    circle: str,
    selector: Literal["first", "second", "left", "right"],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create one tangent line from a point to a circle, selected by first, second, left, or right."""

    return _mutate(document, "create_tangent", {"objectId": object_id, "label": label, "point": point, "circle": circle, "selector": selector})


@mcp.tool(annotations=CREATE)
def create_circle_circle_intersection(
    object_id: str,
    circle_a: str,
    circle_b: str,
    selector: Literal["upper", "lower", "left", "right"],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create one exact circle-circle intersection selected by upper, lower, left, or right."""

    return _mutate(document, "create_circle_circle_intersection", {"objectId": object_id, "label": label, "circleA": circle_a, "circleB": circle_b, "selector": selector})


@mcp.tool(annotations=CREATE)
def create_perpendicular_bisector(
    object_id: str,
    point_a: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the perpendicular bisector of two existing points."""

    return _mutate(document, "create_perpendicular_bisector", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_angle_bisector(
    object_id: str,
    arm_a: str,
    vertex: str,
    arm_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the angle bisector defined by arm point, vertex, and arm point."""

    return _mutate(document, "create_angle_bisector", {"objectId": object_id, "label": label, "pointA": arm_a, "pointB": vertex, "pointC": arm_b})


@mcp.tool(annotations=CREATE)
def create_circumcircle(
    object_id: str,
    point_a: str,
    point_b: str,
    point_c: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the exact circle through three non-collinear points."""

    return _mutate(document, "create_circumcircle", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b, "pointC": point_c})


@mcp.tool(annotations=CREATE)
def create_polygon(
    object_id: str,
    point_ids: list[str],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a closed polygon from three or more existing points (in vertex order)."""

    return _mutate(document, "create_polygon", {"objectId": object_id, "label": label, "pointIds": point_ids})


@mcp.tool(annotations=CREATE)
def create_regular_polygon(
    object_id: str,
    point_a: str,
    point_b: str,
    sides: int,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a regular n-gon from two adjacent vertices and a number of sides (≥3)."""

    return _mutate(document, "create_regular_polygon", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b, "sides": sides})


@mcp.tool(annotations=CREATE)
def create_vector_polygon(
    object_id: str,
    anchor: str,
    offsets: list[Coordinate],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a vector polygon from an anchor point and a list of {x, y} offsets from it (≥2)."""

    return _mutate(document, "create_vector_polygon", {"objectId": object_id, "label": label, "anchor": anchor, "offsets": offsets})


@mcp.tool(annotations=CREATE)
def create_slider(
    object_id: str,
    min_value: float,
    max_value: float,
    value: float,
    step: float,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a slider: min_value < max_value, step > 0, and value between both bounds."""

    return _mutate(document, "create_slider", {
        "objectId": object_id,
        "label": label,
        "min": min_value,
        "max": max_value,
        "value": value,
        "step": step,
    })


@mcp.tool(annotations=CREATE)
def create_distance(
    object_id: str,
    point_a: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a distance measure: the Euclidean distance between two existing points."""

    return _mutate(document, "create_distance", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_angle(
    object_id: str,
    point_a: str,
    vertex: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create an angle measure in degrees (range 0-180) at a vertex between two existing points."""

    return _mutate(document, "create_angle", {"objectId": object_id, "label": label, "pointA": point_a, "vertex": vertex, "pointB": point_b})


@mcp.tool(annotations=CREATE)
def create_area(
    object_id: str,
    polygon: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create an area measure for an existing polygon (always non-negative)."""

    return _mutate(document, "create_area", {"objectId": object_id, "label": label, "polygon": polygon})


@mcp.tool(annotations=CREATE)
def create_slope(
    object_id: str,
    line: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a slope measure for an existing line; undefined for vertical lines."""

    return _mutate(document, "create_slope", {"objectId": object_id, "label": label, "line": line})


@mcp.tool(annotations=CREATE)
def create_point_on_object(
    object_id: str,
    parent: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a point constrained to an existing line, segment, circle, or arc."""

    return _mutate(document, "create_point_on_object", {"objectId": object_id, "label": label, "parent": parent})


@mcp.tool(annotations=CREATE)
def create_reflection_over_line(
    object_id: str,
    source: str,
    line: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Reflect an existing point/line/segment/circle/polygon over an existing line."""

    return _mutate(document, "create_reflection_over_line", {"objectId": object_id, "label": label, "source": source, "line": line})


@mcp.tool(annotations=CREATE)
def create_reflection_over_point(
    object_id: str,
    source: str,
    center: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Reflect an existing point/line/segment/circle/polygon over an existing point."""

    return _mutate(document, "create_reflection_over_point", {"objectId": object_id, "label": label, "source": source, "center": center})


@mcp.tool(annotations=CREATE)
def create_translation(
    object_id: str,
    source: str,
    from_point: str,
    to_point: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Translate an existing object by the vector between two existing points."""

    return _mutate(document, "create_translation", {"objectId": object_id, "label": label, "source": source, "fromPoint": from_point, "toPoint": to_point})


@mcp.tool(annotations=CREATE)
def create_rotation(
    object_id: str,
    source: str,
    center: str,
    degrees: float,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Rotate an existing object around a center point by an angle in degrees."""

    return _mutate(document, "create_rotation", {"objectId": object_id, "label": label, "source": source, "center": center, "degrees": degrees})


@mcp.tool(annotations=CREATE)
def create_homothety(
    object_id: str,
    center: str,
    source: str,
    ratio: float,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Scale an existing point/line/segment/circle/polygon from a center by a numeric ratio (homothety)."""

    return _mutate(document, "create_homothety", {"objectId": object_id, "label": label, "center": center, "source": source, "ratio": ratio})


@mcp.tool(annotations=CREATE)
def create_homothety_by_point(
    object_id: str,
    center: str,
    source: str,
    ratio_point: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Scale an object from a center by |center-ratio_point| / |center-source| (homothety)."""

    return _mutate(document, "create_homothety_by_point", {"objectId": object_id, "label": label, "center": center, "source": source, "ratioPoint": ratio_point})


@mcp.tool(annotations=CREATE)
def create_circle_by_radius(
    object_id: str,
    center: str,
    radius: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a circle from a center point and an existing slider that drives its radius."""

    return _mutate(document, "create_circle_by_radius", {"objectId": object_id, "label": label, "center": center, "radius": radius})


@mcp.tool(annotations=CREATE)
def create_ellipse(
    object_id: str,
    x: float,
    y: float,
    a: float,
    b: float,
    degrees: float = 0,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create an ellipse centered at (x, y) with semi-axes a and b, rotated by degrees."""

    return _mutate(document, "create_ellipse", {"objectId": object_id, "label": label, "x": x, "y": y, "a": a, "b": b, "degrees": degrees})


@mcp.tool(annotations=CREATE)
def create_hyperbola(
    object_id: str,
    x: float,
    y: float,
    a: float,
    b: float,
    degrees: float = 0,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a hyperbola centered at (x, y) with transverse semi-axis a and conjugate b, rotated by degrees."""

    return _mutate(document, "create_hyperbola", {"objectId": object_id, "label": label, "x": x, "y": y, "a": a, "b": b, "degrees": degrees})


@mcp.tool(annotations=CREATE)
def create_parabola(
    object_id: str,
    x: float,
    y: float,
    p: float,
    degrees: float = 0,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a parabola with vertex (x, y) and vertex-focus distance p; it opens right at 0 degrees, up at 90."""

    return _mutate(document, "create_parabola", {"objectId": object_id, "label": label, "x": x, "y": y, "p": p, "degrees": degrees})


@mcp.tool(annotations=CREATE)
def create_ellipse_by_foci(
    object_id: str,
    focus_a: str,
    focus_b: str,
    point: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the ellipse with two existing foci passing through an existing point."""

    return _mutate(document, "create_ellipse_by_foci", {"objectId": object_id, "label": label, "focusA": focus_a, "focusB": focus_b, "point": point})


@mcp.tool(annotations=CREATE)
def create_hyperbola_by_foci(
    object_id: str,
    focus_a: str,
    focus_b: str,
    point: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the hyperbola with two existing foci passing through an existing point."""

    return _mutate(document, "create_hyperbola_by_foci", {"objectId": object_id, "label": label, "focusA": focus_a, "focusB": focus_b, "point": point})


@mcp.tool(annotations=CREATE)
def create_parabola_by_focus(
    object_id: str,
    focus: str,
    line: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create the parabola with an existing focus point and directrix line."""

    return _mutate(document, "create_parabola_by_focus", {"objectId": object_id, "label": label, "focus": focus, "line": line})


@mcp.tool(annotations=CREATE)
def create_conic_focus(
    object_id: str,
    conic: str,
    index: Literal[1, 2],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a focus point of a conic; a parabola only has focus 1."""

    return _mutate(document, "create_conic_focus", {"objectId": object_id, "label": label, "conic": conic, "index": index})


@mcp.tool(annotations=CREATE)
def create_conic_axis(
    object_id: str,
    conic: str,
    index: Literal[1, 2],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create an axis of a conic: 1 passes through the foci, 2 is perpendicular (not for parabolas)."""

    return _mutate(document, "create_conic_axis", {"objectId": object_id, "label": label, "conic": conic, "index": index})


@mcp.tool(annotations=CREATE)
def create_conic_directrix(
    object_id: str,
    conic: str,
    index: Literal[1, 2],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a directrix line of a conic; a parabola only has directrix 1 and a circle has none."""

    return _mutate(document, "create_conic_directrix", {"objectId": object_id, "label": label, "conic": conic, "index": index})


@mcp.tool(annotations=CREATE)
def create_conic_line_intersection(
    object_id: str,
    conic: str,
    line: str,
    index: Literal[1, 2],
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create one exact conic-line intersection; a tangent line only has intersection 1."""

    return _mutate(document, "create_conic_line_intersection", {"objectId": object_id, "label": label, "conic": conic, "line": line, "index": index})


@mcp.tool(annotations=CREATE)
def create_inversion(
    object_id: str,
    source: str,
    circle: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Invert an existing point, line, circle, segment, or polygon in a circle.

    The result kind depends on the source and the inversion circle: a point
    always inverts to a point; a line not through the center inverts to a
    circle through the center (a line through the center maps to itself); a
    circle not through the center inverts to another circle (or, if it passes
    through the center, to a line); a segment not collinear with the center
    inverts to a circular arc (a segment collinear with the center inverts to
    a segment); a polygon inverts edge-by-edge into several new arc/segment
    objects (the first uses `object_id`/`label`, the rest are auto-named).
    """

    return _mutate(document, "create_inversion", {"objectId": object_id, "label": label, "source": source, "circle": circle})


@mcp.tool(annotations=CREATE)
def create_arc(
    object_id: str,
    point_a: str,
    point_mid: str,
    point_b: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a circular arc through three existing points: start, mid, end."""

    return _mutate(document, "create_arc", {"objectId": object_id, "label": label, "pointA": point_a, "pointB": point_mid, "pointC": point_b})


@mcp.tool(annotations=CREATE)
def create_function(
    object_id: str,
    expression: str,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a real-valued function graph y = f(x) from a validated expression."""

    return _mutate(document, "create_function", {"objectId": object_id, "label": label, "expression": expression})


@mcp.tool(annotations=CREATE)
def create_polygon_vertex(
    object_id: str,
    polygon: str,
    index: int,
    document: OptionalDocument = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Create a point bound to the i-th vertex (0-based) of an existing polygon."""

    return _mutate(document, "create_polygon_vertex", {"objectId": object_id, "label": label, "polygon": polygon, "index": index})


@mcp.tool(annotations=UPDATE)
def move_point(object_id: str, x: float, y: float, document: Document) -> dict[str, Any]:
    """Move a free point to (x, y), or slide a point on an object to the nearest position on it."""

    return _mutate(document, "move_point", {"objectId": object_id, "x": x, "y": y})


@mcp.tool(annotations=UPDATE)
def update_object(
    object_id: str,
    document: Document,
    label: str | None = None,
    visible: bool | None = None,
    color: str | None = None,
    stroke_width: float | None = None,
    stroke_dash: StrokeDash | None = None,
) -> dict[str, Any]:
    """Change an object's label, visibility, color (#rrggbb), stroke width (0.5-20), or dash.

    Omitted properties keep their current value.
    """

    return _mutate(document, "update_object", {
        "objectId": object_id,
        "label": label,
        "visible": visible,
        "color": color,
        "strokeWidth": stroke_width,
        "strokeDash": stroke_dash,
    })


@mcp.tool(annotations=UPDATE)
def update_slider(
    object_id: str,
    document: Document,
    value: float | None = None,
    min_value: float | None = None,
    max_value: float | None = None,
    step: float | None = None,
) -> dict[str, Any]:
    """Change a slider and recompute everything it drives. Omitted properties are kept."""

    return _mutate(document, "update_slider", {
        "objectId": object_id,
        "value": value,
        "min": min_value,
        "max": max_value,
        "step": step,
    })


@mcp.tool(annotations=UPDATE)
def update_function(object_id: str, expression: str, document: Document) -> dict[str, Any]:
    """Replace the expression of an existing function graph y = f(x)."""

    return _mutate(document, "update_function", {"objectId": object_id, "expression": expression})


@mcp.tool(annotations=UPDATE)
def update_homothety_ratio(object_id: str, ratio: float, document: Document) -> dict[str, Any]:
    """Set the numeric ratio of an existing homothety."""

    return _mutate(document, "update_homothety_ratio", {"objectId": object_id, "ratio": ratio})


@mcp.tool(annotations=DELETE)
def delete_object(object_id: str, document: Document) -> dict[str, Any]:
    """Delete an object and every object that depends on it; `deletedIds` lists them all."""

    return _mutate(document, "delete_object", {"objectId": object_id})


@mcp.tool(
    description=(
        "Checks geometric consistency only. Does not render anything. `valid` is false when any "
        "object is undefined (for example, the intersection of parallel lines); "
        "`undefinedObjects` explains each one."
    ),
    annotations=READ_ONLY,
)
def validate_construction(document: Document) -> dict[str, Any]:
    workspace = _workspace(document)
    access = workspace.graph_access_map()
    undefined_objects = undefined_objects_from_access_map(access)
    return {
        "valid": not undefined_objects,
        "undefinedObjects": [item.model_dump(by_alias=True) for item in undefined_objects],
        "document": document.model_dump(by_alias=True),
        "graph": graph_view_from_access_map(access).model_dump(by_alias=True),
    }


@mcp.tool(description=SCRIPT_REFERENCE, annotations=REPLACE_GRAPH)
def evaluate_script(
    script: str,
    document_id: str = "script_document",
    title: str = "Script construction",
) -> dict[str, Any]:
    document, _ = evaluate_geometry_script(script, document_id=document_id, title=title)
    workspace = GeometryWorkspace(document)
    graph = graph_view_from_access_map(workspace.graph_access_map())
    return {"document": document.model_dump(by_alias=True), "graph": graph.model_dump(by_alias=True)}


@mcp.tool(
    description=(
        "Returns the current graph and triggers the SVG viewer. Always use this tool after "
        "finishing a construction when the user asks to show, draw, display, or visualize a figure."
    ),
    annotations=READ_ONLY,
    meta=WIDGET_META,
)
def render_current_graph(document: Document) -> CallToolResult:
    graph = graph_view_from_access_map(_workspace(document).graph_access_map())
    return CallToolResult(
        content=[TextContent(type="text", text=graph.model_dump_json(by_alias=True))],
        structuredContent=graph.model_dump(mode="json", by_alias=True),
        # `_meta` reaches the viewer but not the model, so sampled curves cost no context.
        _meta={GEOMETRY_SCENE_META_KEY: render_scene(graph)},
    )


@mcp.tool(annotations=READ_ONLY)
def export_svg(document: Document) -> CallToolResult:
    """Export the validated construction as inline SVG content."""

    graph = graph_view_from_access_map(_workspace(document).graph_access_map())
    svg = render_graph_svg(graph)
    return CallToolResult(
        content=[
            TextContent(type="text", text="GeoLab SVG export"),
            EmbeddedResource(
                type="resource",
                resource=TextResourceContents(
                    uri=f"geolab://exports/{document.id}.svg",
                    mimeType="image/svg+xml",
                    text=svg,
                ),
            ),
        ]
    )


@mcp.tool(annotations=READ_ONLY)
def export_png(document: Document) -> CallToolResult:
    """Export the validated construction as inline PNG image content."""

    graph = graph_view_from_access_map(_workspace(document).graph_access_map())
    encoded = base64.b64encode(render_graph_png(graph)).decode("ascii")
    return CallToolResult(content=[ImageContent(type="image", data=encoded, mimeType="image/png")])


@mcp.tool(annotations=READ_ONLY)
def export_json(document: Document) -> CallToolResult:
    """Export the validated versioned GeoLab document as inline JSON content."""

    validated = _workspace(document).document_snapshot()
    payload = validated.model_dump_json(by_alias=True, indent=2)
    return CallToolResult(
        content=[
            EmbeddedResource(
                type="resource",
                resource=TextResourceContents(
                    uri=f"geolab://exports/{validated.id}.json",
                    mimeType="application/json",
                    text=payload,
                ),
            )
        ]
    )


_BIVARIATE_ERRORS = {
    "invalid_definition": (
        "Invalid domain or parameters: each interval needs min < max, and parameter names must be "
        "lowercase identifiers that do not shadow x, y, pi, e, or a function"
    ),
    "invalid_expression": (
        "Invalid expression: use x, y, pi, e, parameters, + - * / ^ with explicit products, and "
        "sin, cos, tan, exp, ln, log, sqrt, abs"
    ),
    "complexity_limit": "The expression is too long",
    "invalid_levels": "Provide between 1 and 10 distinct finite levels",
    "empty_surface": "The function is undefined over the whole domain",
    "invalid_solid": "Dimensions must be positive numbers with a finite area and volume",
}

Resolution = Annotated[int, Field(ge=3, le=128)]
Elevation = Annotated[float, Field(ge=5, le=85)]
Parameters = dict[str, float] | None


@contextmanager
def _explained_errors() -> Iterator[None]:
    """Translate the stable codes of the numeric modules into actionable messages."""

    try:
        yield
    except ValueError as error:
        raise ValueError(_BIVARIATE_ERRORS.get(str(error), str(error))) from error


def _bivariate(
    expression: str,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    parameters: Parameters,
) -> dict[str, Any]:
    return {
        "version": 1,
        "expression": expression,
        "domain": {"x": [x_min, x_max], "y": [y_min, y_max]},
        "parameters": parameters or {},
    }


def _image_result(png: bytes, summary: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[
            ImageContent(type="image", data=base64.b64encode(png).decode("ascii"), mimeType="image/png"),
            TextContent(type="text", text=json.dumps(summary)),
        ],
        structuredContent=summary,
    )


@mcp.tool(annotations=READ_ONLY)
def evaluate_surface(
    expression: str,
    points: Annotated[list[Coordinate], Field(min_length=1, max_length=256)],
    parameters: Parameters = None,
) -> dict[str, Any]:
    """Evaluate z = f(x, y) at up to 256 points; z is null where the function is undefined."""

    with _explained_errors():
        xs, ys = [point.x for point in points], [point.y for point in points]
        evaluate = compile_bivariate(
            _bivariate(expression, min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1, parameters)
        )
    return {"values": [{"x": x, "y": y, "z": evaluate(x, y)} for x, y in zip(xs, ys)]}


@mcp.tool(annotations=READ_ONLY)
def render_surface(
    expression: str,
    x_min: float = -5,
    x_max: float = 5,
    y_min: float = -5,
    y_max: float = 5,
    parameters: Parameters = None,
    resolution: Resolution = 48,
    azimuth: float = -60,
    elevation: Elevation = 30,
) -> CallToolResult:
    """Draw the surface z = f(x, y) over a rectangle as a PNG, viewed from azimuth/elevation degrees.

    Use explicit products (2*x). Heights are scaled to fit. `minZ` and `maxZ` are taken from the
    samples, so they are not exact extrema; `skippedCells` counts cells at gaps or poles.
    """

    with _explained_errors():
        definition = _bivariate(expression, x_min, x_max, y_min, y_max, parameters)
        surface = sample_surface(definition, resolution)
        png = render_surface_png(surface, definition, azimuth, elevation)
    return _image_result(
        png,
        {"minZ": surface.min_z, "maxZ": surface.max_z, "skippedCells": surface.skipped_cells},
    )


@mcp.tool(annotations=READ_ONLY)
def render_contours(
    expression: str,
    levels: list[float],
    x_min: float = -5,
    x_max: float = 5,
    y_min: float = -5,
    y_max: float = 5,
    parameters: Parameters = None,
    resolution: Resolution = 64,
) -> CallToolResult:
    """Draw the level curves f(x, y) = level (1 to 10 levels) over a rectangle as a PNG.

    `segmentCount` is 0 for levels not found. Features smaller than the grid steps `dx` and `dy`
    can be missed; isolated points and flat regions are not drawn.
    """

    with _explained_errors():
        definition = _bivariate(expression, x_min, x_max, y_min, y_max, parameters)
        contours = sample_contours(definition, resolution, levels)
        png = render_contours_png(contours, definition)
    return _image_result(
        png,
        {
            "dx": contours.dx,
            "dy": contours.dy,
            "curves": [
                {"level": curve.level, "segmentCount": len(curve.segments)} for curve in contours.curves
            ],
        },
    )


SolidKind = Literal["sphere", "cylinder", "cone", "prism"]
_SOLID_DIMENSIONS: dict[str, tuple[str, ...]] = {
    "sphere": ("radius",),
    "cylinder": ("radius", "height"),
    "cone": ("radius", "height"),
    "prism": ("width", "depth", "height"),
}


def _solid(kind: str, **dimensions: float | None) -> dict[str, Any]:
    given = {name: value for name, value in dimensions.items() if value is not None}
    if set(given) != set(_SOLID_DIMENSIONS[kind]):
        raise ValueError(f"A {kind} requires exactly: {', '.join(_SOLID_DIMENSIONS[kind])}")
    return {"kind": kind, **given}


@mcp.tool(annotations=READ_ONLY)
def measure_solid(
    kind: SolidKind,
    radius: float | None = None,
    height: float | None = None,
    width: float | None = None,
    depth: float | None = None,
) -> dict[str, Any]:
    """Compute the total surface area and volume of a closed solid.

    sphere: radius. cylinder and cone (right circular): radius, height. prism (rectangular):
    width, depth, height.
    """

    with _explained_errors():
        solid = _solid(kind, radius=radius, height=height, width=width, depth=depth)
        return {"solid": solid, **measure_geometry_solid(solid)}


@mcp.tool(annotations=READ_ONLY)
def render_solid(
    kind: SolidKind,
    radius: float | None = None,
    height: float | None = None,
    width: float | None = None,
    depth: float | None = None,
    azimuth: float = -60,
    elevation: Elevation = 25,
) -> CallToolResult:
    """Draw a solid as a PNG with its area and volume. Same dimensions as measure_solid."""

    with _explained_errors():
        solid = _solid(kind, radius=radius, height=height, width=width, depth=depth)
        png = render_solid_png(solid, azimuth, elevation)
        return _image_result(png, {"solid": solid, **measure_geometry_solid(solid)})


mcp_http_app = mcp.streamable_http_app()

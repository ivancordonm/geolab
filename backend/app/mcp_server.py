"""Stateless MCP adapter exposing deterministic GeoLab geometry tools."""

from __future__ import annotations

import base64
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

from pydantic import WithJsonSchema

from app.agent.tools import (
    create_geometry_tool_registry,
    graph_view_from_access_map,
    undefined_objects_from_access_map,
)
from app.geometry.models import Coordinate, GeometryDocument, GeometryViewport
from app.geometry.rendering import render_graph_png, render_graph_svg, render_scene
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


mcp_http_app = mcp.streamable_http_app()

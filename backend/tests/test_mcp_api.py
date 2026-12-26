from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.geometry.script import SUPPORTED_COMMANDS
from app.main import app
from app.mcp_widget import GEOMETRY_WIDGET_MIME_TYPE, GEOMETRY_WIDGET_URI

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


@pytest.fixture(scope="module")
def mcp_client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def rpc(client: TestClient, method: str, params: dict[str, Any], request_id: int = 1):
    return client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
    )


def test_mcp_initializes_at_exact_public_endpoint(mcp_client: TestClient) -> None:
    response = rpc(
        mcp_client,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "geolab-tests", "version": "1.0"},
        },
    )

    assert response.status_code == 200
    assert response.history == []
    payload = response.json()["result"]
    assert payload["serverInfo"]["name"] == "GeoLab"
    assert payload["capabilities"]["tools"]["listChanged"] is False


def test_mcp_lists_registered_tools_with_safety_annotations(mcp_client: TestClient) -> None:
    response = rpc(mcp_client, "tools/list", {}, request_id=2)

    assert response.status_code == 200
    tools = {tool["name"]: tool for tool in response.json()["result"]["tools"]}
    assert len(tools) == 61
    # The document schema must stay an outline, not be repeated in full per tool.
    assert len(response.content) < 100_000
    assert {
        "create_reflection_over_line",
        "create_reflection_over_point",
        "create_translation",
        "create_rotation",
        "create_homothety",
        "create_inversion",
        "create_arc",
        "create_function",
        "create_polygon_vertex",
    } <= tools.keys()
    assert "get_current_graph" not in tools
    assert tools["render_current_graph"]["annotations"]["readOnlyHint"] is True
    assert "Always use this tool" in tools["render_current_graph"]["description"]
    assert tools["create_point"]["annotations"]["readOnlyHint"] is False
    assert tools["evaluate_script"]["annotations"]["destructiveHint"] is True
    assert tools["render_current_graph"]["_meta"]["ui"]["resourceUri"] == GEOMETRY_WIDGET_URI
    assert "_meta" not in tools["validate_construction"]
    assert "does not render" in tools["validate_construction"]["description"].lower()
    assert tools["create_line"]["inputSchema"]["required"] == [
        "object_id",
        "point_a",
        "point_b",
    ]
    selector = tools["create_circle_circle_intersection"]["inputSchema"]["properties"]["selector"]
    assert selector["enum"] == ["upper", "lower", "left", "right"]


def call_tool(
    client: TestClient,
    name: str,
    arguments: dict[str, Any],
    request_id: int,
) -> dict[str, Any]:
    response = rpc(
        client,
        "tools/call",
        {"name": name, "arguments": arguments},
        request_id=request_id,
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is False
    return result


def test_mcp_tools_chain_documents_across_calls(
    mcp_client: TestClient,
) -> None:
    first = call_tool(
        mcp_client,
        "create_point",
        {"object_id": "A", "x": 0, "y": 0},
        3,
    )
    document = first["structuredContent"]["document"]
    # A fresh call with no `document` starts from an empty construction, proving
    # each tool call is independently stateless rather than reading shared state.
    isolated = call_tool(
        mcp_client,
        "create_point",
        {"object_id": "Z", "x": 9, "y": 9},
        99,
    )
    assert [item["id"] for item in isolated["structuredContent"]["document"]["objects"]] == ["Z"]

    second = call_tool(
        mcp_client,
        "create_point",
        {"object_id": "B", "x": 4, "y": 0, "document": document},
        4,
    )
    assert [item["id"] for item in second["structuredContent"]["document"]["objects"]] == [
        "A",
        "B",
    ]


def test_mcp_constructs_validates_and_renders_equilateral_triangle(
    mcp_client: TestClient,
) -> None:
    document: dict[str, Any] | None = None
    calls = [
        ("create_point", {"object_id": "A", "x": 0, "y": 0}),
        ("create_point", {"object_id": "B", "x": 4, "y": 0}),
        ("create_circle", {"object_id": "cA", "center": "A", "point": "B"}),
        ("create_circle", {"object_id": "cB", "center": "B", "point": "A"}),
        (
            "create_circle_circle_intersection",
            {"object_id": "C", "circle_a": "cA", "circle_b": "cB", "selector": "upper"},
        ),
        ("create_segment", {"object_id": "AB", "point_a": "A", "point_b": "B"}),
        ("create_segment", {"object_id": "AC", "point_a": "A", "point_b": "C"}),
        ("create_segment", {"object_id": "BC", "point_a": "B", "point_b": "C"}),
    ]
    for request_id, (name, arguments) in enumerate(calls, start=10):
        if document is not None:
            arguments["document"] = document
        result = call_tool(mcp_client, name, arguments, request_id)
        document = result["structuredContent"]["document"]

    assert document is not None
    validation = call_tool(mcp_client, "validate_construction", {"document": document}, 30)
    assert validation["structuredContent"]["valid"] is True
    rendered = call_tool(mcp_client, "render_current_graph", {"document": document}, 31)
    # structuredContent is the compact GraphView (documentId, revision, objects, ...)
    assert "documentId" in rendered["structuredContent"]
    assert isinstance(rendered["structuredContent"]["objects"], list)
    # 8 objects: A, B, cA, cB, C + segments AB, AC, BC
    assert len(rendered["structuredContent"]["objects"]) == 8


def test_mcp_inline_exports(mcp_client: TestClient) -> None:
    created = call_tool(
        mcp_client,
        "create_point",
        {"object_id": "A", "x": 1, "y": 2},
        40,
    )
    document = created["structuredContent"]["document"]
    svg = call_tool(mcp_client, "export_svg", {"document": document}, 41)
    png = call_tool(mcp_client, "export_png", {"document": document}, 42)
    exported_json = call_tool(mcp_client, "export_json", {"document": document}, 43)
    assert svg["content"][1]["resource"]["mimeType"] == "image/svg+xml"
    assert png["content"][0]["mimeType"] == "image/png"
    assert exported_json["content"][0]["resource"]["mimeType"] == "application/json"


def test_mcp_exposes_svg_widget_resource(mcp_client: TestClient) -> None:
    listed = rpc(mcp_client, "resources/list", {}, request_id=4)
    assert listed.status_code == 200
    resources = listed.json()["result"]["resources"]
    widget = next(resource for resource in resources if resource["uri"] == GEOMETRY_WIDGET_URI)
    assert widget["mimeType"] == GEOMETRY_WIDGET_MIME_TYPE
    assert widget["_meta"]["ui"]["prefersBorder"] is True

    read = rpc(mcp_client, "resources/read", {"uri": GEOMETRY_WIDGET_URI}, request_id=5)
    assert read.status_code == 200
    content = read.json()["result"]["contents"][0]
    assert content["mimeType"] == GEOMETRY_WIDGET_MIME_TYPE
    assert content["_meta"]["ui"]["csp"] == {"connectDomains": [], "resourceDomains": []}
    assert content["_meta"]["ui"]["domain"] == "https://geolab-seven.vercel.app"
    assert "ui/notifications/tool-result" in content["text"]
    # Without this handshake a compliant host never sends the tool result.
    assert "ui/initialize" in content["text"]
    assert "ui/notifications/initialized" in content["text"]
    assert "<svg" not in content["text"]  # SVG is generated safely from structured data.


def call_error(client: TestClient, name: str, arguments: dict[str, Any]) -> str:
    response = rpc(client, "tools/call", {"name": name, "arguments": arguments})
    result = response.json()["result"]
    assert result["isError"] is True
    return result["content"][0]["text"]


def script_document(client: TestClient, script: str) -> dict[str, Any]:
    return call_tool(client, "evaluate_script", {"script": script}, 50)["structuredContent"]["document"]


def created_value(result: dict[str, Any]) -> dict[str, Any]:
    return result["structuredContent"]["graph"]["objects"][-1]["value"]


BASE = """
A = Point(-3, 0)
B = Point(3, 0)
P = Point(0, 4)
l = Line(A, B)
k = Slider(1, 5, 2, 1)
s = Segment(A, P)
E = Ellipse(0, 0, 5, 3, 0)
"""


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("create_circle_by_radius", {"center": "A", "radius": "k"}, {"type": "circle", "radius": 2}),
        ("create_ellipse", {"x": 1, "y": 2, "a": 5, "b": 3}, {"family": "ellipse", "x": 1, "a": 5, "dx": 1}),
        ("create_hyperbola", {"x": 0, "y": 0, "a": 2, "b": 1, "degrees": 90}, {"family": "hyperbola", "dy": 1}),
        ("create_parabola", {"x": 0, "y": 0, "p": 1, "degrees": 90}, {"family": "parabola", "p": 1, "dy": 1}),
        ("create_ellipse_by_foci", {"focus_a": "A", "focus_b": "B", "point": "P"}, {"family": "ellipse", "a": 5, "b": 4}),
        ("create_hyperbola_by_foci", {"focus_a": "A", "focus_b": "P", "point": "B"}, {"family": "hyperbola", "a": 0.5}),
        ("create_parabola_by_focus", {"focus": "P", "line": "l"}, {"family": "parabola", "p": 2, "y": 2}),
        ("create_conic_focus", {"conic": "E", "index": 2}, {"type": "point", "x": 4, "y": 0}),
        ("create_conic_axis", {"conic": "E", "index": 1}, {"type": "line", "a": 0, "b": 1, "c": 0}),
        ("create_conic_directrix", {"conic": "E", "index": 2}, {"type": "line", "a": 1, "b": 0, "c": -6.25}),
        ("create_conic_line_intersection", {"conic": "E", "line": "l", "index": 1}, {"type": "point", "x": -5, "y": 0}),
        ("create_homothety", {"center": "A", "source": "s", "ratio": 2}, {"type": "segment", "end": {"x": 3, "y": 8}}),
        ("create_homothety_by_point", {"center": "A", "source": "P", "ratio_point": "B"}, {"type": "point", "x": 0.6}),
    ],
)
def test_mcp_conic_circle_and_homothety_tools(
    mcp_client: TestClient, tool: str, arguments: dict[str, Any], expected: dict[str, Any]
) -> None:
    document = script_document(mcp_client, BASE)
    result = call_tool(mcp_client, tool, {"object_id": "new", "document": document, **arguments}, 51)
    value = created_value(result)
    for key, wanted in expected.items():
        assert value[key] == (pytest.approx(wanted) if isinstance(wanted, (int, float)) else wanted)


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("create_line", {"point_a": "A", "point_b": "A"}, "coincident_points"),
        ("create_slider", {"min_value": 5, "max_value": 1, "value": 3, "step": 1}, "min must be less than max"),
        ("create_slider", {"min_value": 1, "max_value": 5, "value": 9, "step": 1}, "between min and max"),
        ("create_slider", {"min_value": 1, "max_value": 5, "value": 2, "step": -1}, "step must be positive"),
        ("create_vector_polygon", {"anchor": "A", "offsets": [{"x": 1, "y": 0}, {"x": 1}]}, "offsets.1.y"),
        ("create_ellipse", {"x": 0, "y": 0, "a": 0, "b": 1}, "a: Input should be greater"),
        ("create_homothety", {"center": "A", "source": "s", "ratio": 0}, "zero homothety ratio"),
        ("create_homothety", {"center": "A", "source": "E", "ratio": 2}, "but it is a conic"),
        ("create_circle_by_radius", {"center": "A", "radius": "B"}, "must be a slider"),
        ("create_ellipse_by_foci", {"focus_a": "A", "focus_b": "B", "point": "A"}, "degenerate_conic"),
    ],
)
def test_mcp_rejects_invalid_constructions_with_useful_messages(
    mcp_client: TestClient, tool: str, arguments: dict[str, Any], message: str
) -> None:
    document = script_document(mcp_client, BASE)
    text = call_error(mcp_client, tool, {"object_id": "new", "document": document, **arguments})
    assert message in text.replace("\n", ".")


def test_mcp_still_validates_documents_behind_the_outline_schema(mcp_client: TestClient) -> None:
    broken = {"id": "d", "title": "d", "objects": [{"id": "A", "label": "A", "kind": "point"}]}
    assert "definition" in call_error(mcp_client, "validate_construction", {"document": broken})


def test_mcp_validation_reports_undefined_objects(mcp_client: TestClient) -> None:
    document = script_document(
        mcp_client, "l = Line((0, 0), (1, 0))\nm = Line((0, 1), (1, 1))\nX = IntersectionLL(l, m)"
    )
    content = call_tool(mcp_client, "validate_construction", {"document": document}, 52)["structuredContent"]
    assert content["valid"] is False
    assert [(item["id"], item["code"]) for item in content["undefinedObjects"]] == [("X", "parallel_lines")]


def test_mcp_script_reference_lists_every_command(mcp_client: TestClient) -> None:
    tools = rpc(mcp_client, "tools/list", {}).json()["result"]["tools"]
    description = next(tool["description"] for tool in tools if tool["name"] == "evaluate_script")
    assert [command for command in SUPPORTED_COMMANDS if f"{command}(" not in description] == []


def test_mcp_render_sends_curves_to_the_viewer_only(mcp_client: TestClient) -> None:
    document = script_document(mcp_client, "E = Ellipse(0, 0, 5, 3, 0)\nf = Function(sin(x))")
    result = call_tool(mcp_client, "render_current_graph", {"document": document}, 53)
    scene = result["_meta"]["geolab/scene"]
    assert set(scene["curves"]) == {"E", "f"}
    assert scene["bounds"]["minX"] < -5
    assert "curves" not in result["structuredContent"]
    assert "curves" not in result["content"][0]["text"]


EDITABLE = """
O = Point(0, 0)
A = Point(4, 0)
B = Point(0, 4)
l = Line(O, A)
s = Segment(O, A)
c = Circle(O, A)
r = Arc(A, (3, 3), B)
onl = Point(l)
ons = Point(s)
onc = Point(c)
onr = Point(r)
M = Midpoint(A, B)
k = Slider(1, 5, 2, 1)
ck = Circle(O, k)
f = Function(x^2)
h = Homothety(O, s, 2)
hp = Homothety(O, A, B)
"""


def value_of(result: dict[str, Any], object_id: str) -> dict[str, Any]:
    graph = result["structuredContent"]["graph"]
    return graph["objects"][graph["idMap"][object_id]]["value"]


@pytest.mark.parametrize(
    ("tool", "arguments", "check", "expected"),
    [
        ("move_point", {"object_id": "A", "x": 8, "y": 2}, "M", {"x": 4, "y": 3}),
        ("move_point", {"object_id": "onl", "x": -7, "y": 5}, "onl", {"x": -7, "y": 0}),
        ("move_point", {"object_id": "ons", "x": 3, "y": 5}, "ons", {"x": 3, "y": 0}),
        ("move_point", {"object_id": "ons", "x": 99, "y": 0}, "ons", {"x": 4, "y": 0}),
        ("move_point", {"object_id": "onc", "x": 0, "y": -9}, "onc", {"x": 0, "y": -4}),
        ("move_point", {"object_id": "onr", "x": 9, "y": -1}, "onr", {"x": 4, "y": 0}),
        ("update_slider", {"object_id": "k", "value": 3}, "ck", {"radius": 3}),
        ("update_slider", {"object_id": "k", "value": 9, "max_value": 10}, "ck", {"radius": 9}),
        ("update_function", {"object_id": "f", "expression": "x + 1"}, "f", {"expression": "x + 1"}),
        ("update_homothety_ratio", {"object_id": "h", "ratio": 3}, "h", {"end": {"x": 12, "y": 0}}),
        ("update_homothety_ratio", {"object_id": "hp", "ratio": -1}, "hp", {"x": -4, "y": 0}),
    ],
)
def test_mcp_edits_recompute_dependants(
    mcp_client: TestClient, tool: str, arguments: dict[str, Any], check: str, expected: dict[str, Any]
) -> None:
    document = script_document(mcp_client, EDITABLE)
    result = call_tool(mcp_client, tool, {"document": document, **arguments}, 60)
    value = value_of(result, check)
    for key, wanted in expected.items():
        assert value[key] == (pytest.approx(wanted, abs=1e-9) if isinstance(wanted, (int, float)) else wanted)
    # The returned document must reproduce the edit on its own.
    again = call_tool(mcp_client, "render_current_graph", {"document": result["structuredContent"]["document"]}, 61)
    assert value_of({"structuredContent": {"graph": again["structuredContent"]}}, check) == value


def test_mcp_updates_presentation_and_keeps_omitted_properties(mcp_client: TestClient) -> None:
    document = script_document(mcp_client, EDITABLE)
    first = call_tool(
        mcp_client, "update_object", {"object_id": "s", "color": "#ff0000", "document": document}, 62
    )
    second = call_tool(
        mcp_client,
        "update_object",
        {
            "object_id": "s",
            "label": "base",
            "stroke_dash": "dashed",
            "stroke_width": 4,
            "document": first["structuredContent"]["document"],
        },
        63,
    )["structuredContent"]
    updated = second["updatedObject"]
    assert updated["label"] == "base"
    assert (updated["style"]["color"], updated["style"]["strokeWidth"]) == ("#ff0000", 4)
    svg = call_tool(mcp_client, "export_svg", {"document": second["document"]}, 64)
    text = svg["content"][1]["resource"]["text"]
    assert 'stroke="#ff0000" stroke-width="4" stroke-dasharray="10 6"' in text
    hidden = call_tool(
        mcp_client, "update_object", {"object_id": "base", "visible": False, "document": second["document"]}, 65
    )
    svg = call_tool(mcp_client, "export_svg", {"document": hidden["structuredContent"]["document"]}, 66)
    assert "#ff0000" not in svg["content"][1]["resource"]["text"]


def test_mcp_delete_cascades_and_cleans_groups(mcp_client: TestClient) -> None:
    document = script_document(mcp_client, "s = Segment((0, 0), (1, 1))\nQ = Point(5, 5)")
    assert document["groups"]
    content = call_tool(mcp_client, "delete_object", {"object_id": "A", "document": document}, 67)["structuredContent"]
    assert content["deletedIds"] == ["A", "s"]
    assert [item["id"] for item in content["document"]["objects"]] == ["B", "Q"]
    assert content["document"]["groups"] == []


def test_mcp_edit_reports_dependants_that_became_undefined(mcp_client: TestClient) -> None:
    document = script_document(mcp_client, EDITABLE)
    content = call_tool(
        mcp_client, "move_point", {"object_id": "A", "x": 0, "y": 0, "document": document}, 68
    )["structuredContent"]
    assert {"l", "onl"} <= {item["id"] for item in content["undefinedObjects"]}


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("move_point", {"object_id": "M", "x": 0, "y": 0}, "derived from other objects"),
        ("move_point", {"object_id": "l", "x": 0, "y": 0}, "must be a point"),
        ("update_object", {"object_id": "A"}, "at least one property"),
        ("update_object", {"object_id": "A", "color": "red\" onload=\"x"}, "color"),
        ("update_object", {"object_id": "A", "label": "B"}, "labels must be unique"),
        ("update_object", {"object_id": "A", "label": " "}, "must not be blank"),
        ("update_slider", {"object_id": "k", "value": 9}, "between min and max"),
        ("update_function", {"object_id": "f", "expression": "x + y"}, "Only the real variable x"),
        ("update_homothety_ratio", {"object_id": "h", "ratio": 0}, "zero homothety ratio"),
        ("update_homothety_ratio", {"object_id": "A", "ratio": 2}, "is not a homothety"),
        ("delete_object", {"object_id": "nope"}, "Unknown geometry object"),
    ],
)
def test_mcp_rejects_invalid_edits(
    mcp_client: TestClient, tool: str, arguments: dict[str, Any], message: str
) -> None:
    document = script_document(mcp_client, EDITABLE)
    assert message in call_error(mcp_client, tool, {"document": document, **arguments})


def test_mcp_surface_tools(mcp_client: TestClient) -> None:
    values = call_tool(
        mcp_client,
        "evaluate_surface",
        {"expression": "a/x + y", "parameters": {"a": 2}, "points": [{"x": 1, "y": 3}, {"x": 0, "y": 0}]},
        70,
    )["structuredContent"]["values"]
    assert [item["z"] for item in values] == [5, None]

    surface = call_tool(mcp_client, "render_surface", {"expression": "x*y", "x_max": 2, "x_min": -2}, 71)
    assert surface["content"][0]["mimeType"] == "image/png"
    assert surface["structuredContent"] == {"minZ": -10, "maxZ": 10, "skippedCells": 0}

    contours = call_tool(mcp_client, "render_contours", {"expression": "x^2+y^2", "levels": [4, -1]}, 72)
    assert contours["content"][0]["type"] == "image"
    found = [curve["segmentCount"] > 0 for curve in contours["structuredContent"]["curves"]]
    assert found == [True, False]


def test_mcp_solid_tools(mcp_client: TestClient) -> None:
    arguments = {"kind": "prism", "width": 1, "depth": 2, "height": 3}
    measured = call_tool(mcp_client, "measure_solid", arguments, 73)["structuredContent"]
    assert (measured["area"], measured["volume"]) == (22, 6)
    rendered = call_tool(mcp_client, "render_solid", arguments, 74)
    assert rendered["content"][0]["mimeType"] == "image/png"
    assert rendered["structuredContent"] == measured


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("measure_solid", {"kind": "sphere", "radius": 1, "height": 2}, "requires exactly: radius"),
        ("measure_solid", {"kind": "cone", "radius": 1}, "requires exactly: radius, height"),
        ("render_solid", {"kind": "sphere", "radius": -1}, "positive numbers"),
        ("render_surface", {"expression": "2x"}, "explicit products"),
        ("render_surface", {"expression": "x", "x_min": 1, "x_max": 1}, "min < max"),
        ("render_surface", {"expression": "x", "resolution": 500}, "less than or equal to 128"),
        ("render_contours", {"expression": "x", "levels": []}, "between 1 and 10"),
        ("render_surface", {"expression": "ln(-1)"}, "undefined over the whole domain"),
    ],
)
def test_mcp_rejects_invalid_3d_input(
    mcp_client: TestClient, tool: str, arguments: dict[str, Any], message: str
) -> None:
    assert message in call_error(mcp_client, tool, arguments)

import pytest

import app.geometry.script as script_module
from app.geometry.engine import GeometryGraph
from app.geometry.models import Point, geometry_document_from_json, geometry_document_to_json
from app.geometry.script import ConstructionScriptError, evaluate_script, parse_script

VALID_SCRIPT = """# A triangle with dependent constructions
A = Point(0, 0)
B = Point(4, 0)
C = Point(2, 3)
AB = Line(A, B)
base = Segment(A, B)
M = Midpoint(A, B)
p = ParallelLine(C, AB)
h = PerpendicularLine(C, AB)
c1 = Circle(A, C)
"""


def test_parser_preserves_statement_line_numbers_and_ignores_comments() -> None:
    statements = parse_script(VALID_SCRIPT)

    assert [statement.target for statement in statements] == [
        "A",
        "B",
        "C",
        "AB",
        "base",
        "M",
        "p",
        "h",
        "c1",
    ]
    assert statements[0].line == 2
    assert statements[3].command == "Line"
    assert statements[3].arguments == ("A", "B")


def test_valid_script_converts_to_shared_model_and_evaluates() -> None:
    document, values = evaluate_script(
        VALID_SCRIPT,
        document_id="triangle_doc",
        title="Triangle",
    )

    assert document.id == "triangle_doc"
    assert document.title == "Triangle"
    assert [obj.id for obj in document.objects] == [
        "A",
        "B",
        "C",
        "AB",
        "base",
        "M",
        "p",
        "h",
        "c1",
    ]
    assert document.objects[3].definition.type == "through_points"
    assert values["M"].model_dump() == {"type": "point", "x": 2.0, "y": 0.0}
    assert values["h"].model_dump() == {"type": "line", "a": 1.0, "b": 0.0, "c": -2.0}
    assert values["c1"].type == "circle"


def test_frontend_export_equivalent_script_round_trips_vertex_and_arc() -> None:
    script = (
        "A = Point(0, 0)\n"
        "B = Point(4, 0)\n"
        "C = Point(2, 3)\n"
        "poly = Polygon(A, B, C)\n"
        "V = Vertex(poly, 1)\n"
        "arc = Arc(A, C, B)"
    )

    document, values = evaluate_script(script, document_id="frontend-round-trip")
    restored = geometry_document_from_json(geometry_document_to_json(document))
    restored_values = GeometryGraph(restored).values

    assert [obj.definition.type for obj in restored.objects[-2:]] == [
        "polygon_vertex",
        "arc_through_points",
    ]
    assert restored.objects[3].model_dump(by_alias=True)["definition"]["points"] == [
        "A",
        "B",
        "C",
    ]
    assert restored_values["V"] == values["V"]
    assert restored_values["arc"] == values["arc"]


def test_function_command_creates_a_graph_object() -> None:
    document, values = evaluate_script("f = Function(y = x^2 - 3)")

    assert document.objects[0].kind == "function"
    assert document.objects[0].definition.type == "function_expression"
    assert document.objects[0].definition.expression == "x^2 - 3"
    assert values["f"].model_dump() == {"type": "function", "expression": "x^2 - 3"}


def test_function_command_supports_real_elementary_functions_and_implicit_products() -> None:
    document, values = evaluate_script("f = Function(y = 2x*sin(pi*x) + sqrt(abs(x)) + exp(-x^2))")

    assert document.objects[0].definition.expression == "2*x*sin(pi*x) + sqrt(Abs(x)) + exp(-x^2)"
    assert values["f"].model_dump() == {
        "type": "function",
        "expression": "2*x*sin(pi*x) + sqrt(Abs(x)) + exp(-x^2)",
    }


@pytest.mark.parametrize(
    ("script", "code", "line"),
    [
        ("A Point(0, 0)", "invalid_syntax", 1),
        ("A = Hexagon(0, 0)", "unknown_command", 1),
        ("A = Point(0)", "expected_reference", 1),
        ("A = Point(x, 0)", "expected_number", 1),
        ("AB = Line(A, B)", "undefined_reference", 1),
        ("f = Function(y = gamma(x))", "unsupported_function_expression", 1),
        ("A = Point(0, 0)\nA = Point(1, 1)", "duplicate_assignment", 2),
        (
            "A = Point(0, 0)\nB = Point(1, 0)\ns = Segment(A, B)\np = ParallelLine(A, s)",
            "invalid_reference_type",
            4,
        ),
        ("# comments only", "empty_script", 1),
    ],
)
def test_invalid_scripts_return_structured_line_numbered_errors(
    script: str,
    code: str,
    line: int,
) -> None:
    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    diagnostic = error_info.value.diagnostic
    assert diagnostic.code == code
    assert diagnostic.line == line
    assert diagnostic.column >= 1


def test_references_must_be_defined_before_use() -> None:
    script = "AB = Line(A, B)\nA = Point(0, 0)\nB = Point(1, 0)"

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    diagnostic = error_info.value.diagnostic
    assert diagnostic.code == "undefined_reference"
    assert diagnostic.line == 1
    assert "defined before" in diagnostic.message


# ─── Conformance: polygon construction variants ──────────────────────────────

import math  # noqa: E402 (conformance fixtures share the module)


def test_basic_polygon_evaluates_to_triangle_vertices() -> None:
    """Polígono básico — 3 puntos libres, vértices copiados tal cual."""
    script = "A = Point(0, 0)\nB = Point(4, 0)\nC = Point(2, 3)\npoly = Polygon(A, B, C)"
    _, values = evaluate_script(script)

    v = values["poly"]
    assert v.type == "polygon"
    assert len(v.vertices) == 3
    assert v.vertices[0].model_dump() == pytest.approx({"x": 0.0, "y": 0.0}, abs=1e-9)
    assert v.vertices[1].model_dump() == pytest.approx({"x": 4.0, "y": 0.0}, abs=1e-9)
    assert v.vertices[2].model_dump() == pytest.approx({"x": 2.0, "y": 3.0}, abs=1e-9)


def test_regular_polygon_square_vertices_are_correct() -> None:
    """Polígono regular — cuadrado a partir de A=(0,0), B=(1,0), 4 lados.
    Vértices esperados (CCW exterior angle = 2π/4 = π/2):
      v0=(0,0), v1=(1,0), v2=(1,1), v3=(0,1)
    """
    script = "A = Point(0, 0)\nB = Point(1, 0)\npoly = Polygon(A, B, 4)"
    _, values = evaluate_script(script)

    v = values["poly"]
    assert v.type == "polygon"
    assert len(v.vertices) == 4
    assert v.vertices[0].model_dump() == pytest.approx({"x": 0.0, "y": 0.0}, abs=1e-9)
    assert v.vertices[1].model_dump() == pytest.approx({"x": 1.0, "y": 0.0}, abs=1e-9)
    assert v.vertices[2].model_dump() == pytest.approx({"x": 1.0, "y": 1.0}, abs=1e-9)
    assert v.vertices[3].model_dump() == pytest.approx({"x": 0.0, "y": 1.0}, abs=1e-9)


def test_regular_polygon_equilateral_triangle_side_length() -> None:
    """Triángulo equilátero: todos los lados tienen la misma longitud."""
    script = "A = Point(0, 0)\nB = Point(2, 0)\npoly = Polygon(A, B, 3)"
    _, values = evaluate_script(script)

    verts = values["poly"].vertices
    assert len(verts) == 3
    for i in range(3):
        j = (i + 1) % 3
        dist = math.sqrt((verts[j].x - verts[i].x) ** 2 + (verts[j].y - verts[i].y) ** 2)
        assert dist == pytest.approx(2.0, abs=1e-9)


def test_vector_polygon_vertices_relative_to_anchor() -> None:
    """Polígono vectorial — ancla en (1,1), offsets relativos (1,0) y (0,1)."""
    script = "A = Point(1, 1)\npoly = VectorPolygon(A, (1, 0), (0, 1))"
    _, values = evaluate_script(script)

    v = values["poly"]
    assert v.type == "polygon"
    assert len(v.vertices) == 3
    assert v.vertices[0].model_dump() == pytest.approx({"x": 1.0, "y": 1.0}, abs=1e-9)
    assert v.vertices[1].model_dump() == pytest.approx({"x": 2.0, "y": 1.0}, abs=1e-9)
    assert v.vertices[2].model_dump() == pytest.approx({"x": 1.0, "y": 2.0}, abs=1e-9)


# ---------------------------------------------------------------------------
# Inline coordinate tuple tests
# ---------------------------------------------------------------------------


def test_segment_from_two_inline_coordinates_produces_three_objects() -> None:
    document, values = evaluate_script("s = Segment((1, 2), (3, 4))")

    ids = [obj.id for obj in document.objects]
    # Two auto-named points + the segment.
    assert len(ids) == 3
    point_ids = ids[:2]
    segment_id = ids[2]
    assert segment_id == "s"
    # All three objects evaluated successfully.
    for pid in point_ids:
        assert values[pid].type == "point"
    seg_val = values["s"]
    assert seg_val.type == "segment"
    assert seg_val.start.x == pytest.approx(1.0)
    assert seg_val.start.y == pytest.approx(2.0)
    assert seg_val.end.x == pytest.approx(3.0)
    assert seg_val.end.y == pytest.approx(4.0)
    # Segment definition references the auto-created point ids.
    seg_def = document.objects[2].definition
    assert seg_def.type == "between_points"
    assert seg_def.point_a == point_ids[0]
    assert seg_def.point_b == point_ids[1]
    assert [group.model_dump(by_alias=True) for group in document.groups] == [
        {
            "id": "g1",
            "label": "Segment",
            "members": [
                {"objectId": point_ids[0], "role": "input"},
                {"objectId": point_ids[1], "role": "input"},
                {"objectId": "s", "role": "primary"},
            ],
        }
    ]


def test_only_inline_points_created_by_the_statement_join_its_group() -> None:
    document, _ = evaluate_script("A = Point(5, 0)\nc = Circle((0, 0), A)")

    assert len(document.groups) == 1
    assert [(member.object_id, member.role) for member in document.groups[0].members] == [
        ("B", "input"),
        ("c", "primary"),
    ]


def test_statements_using_only_existing_inputs_do_not_create_groups() -> None:
    document, _ = evaluate_script(
        "A = Point(0, 0)\nB = Point(1, 0)\nc = Circle(A, B)"
    )

    assert document.groups == []


def test_multiple_primary_outputs_are_recorded_in_one_statement_group(monkeypatch) -> None:
    def build_multiple(statement, symbols, objects):
        return [
            Point(id=statement.target, label=statement.target, definition={"type": "free", "x": 0, "y": 0}),
            Point(id="second", label="second", definition={"type": "free", "x": 1, "y": 0}),
        ]

    monkeypatch.setattr(script_module, "_build_object", build_multiple)

    document, _ = evaluate_script("first = Point(0, 0)")

    assert [(member.object_id, member.role) for member in document.groups[0].members] == [
        ("first", "primary"),
        ("second", "primary"),
    ]


def test_line_from_two_inline_coordinates() -> None:
    document, values = evaluate_script("L = Line((0, 0), (1, 0))")

    assert len(document.objects) == 3
    assert document.objects[2].id == "L"
    line_val = values["L"]
    assert line_val.type == "line"
    # Horizontal line y=0: b=1, c=0 (normalized).
    assert line_val.b == pytest.approx(1.0) or line_val.a == pytest.approx(0.0)


def test_circle_inline_center_and_existing_point() -> None:
    script = "A = Point(5, 0)\nc = Circle((0, 0), A)"
    document, values = evaluate_script(script)

    # A (explicit) + auto-named center point + circle = 3 objects.
    assert len(document.objects) == 3
    circle_val = values["c"]
    assert circle_val.type == "circle"
    assert circle_val.radius == pytest.approx(5.0)


def test_reflection_can_transform_a_segment_and_circle() -> None:
    script = "\n".join(
        [
            "A = Point(1, 1)",
            "B = Point(3, 1)",
            "C = Point(0, 0)",
            "D = Point(0, 2)",
            "axis = Line(C, D)",
            "s = Segment(A, B)",
            "sr = Reflection(s, axis)",
            "cr = Circle(A, B)",
            "cr2 = Reflection(cr, C)",
        ]
    )
    document, values = evaluate_script(script)

    reflected_segment = next(obj for obj in document.objects if obj.id == "sr")
    assert reflected_segment.kind == "segment"
    assert values["sr"].type == "segment"
    assert values["sr"].start.model_dump() == pytest.approx({"x": -1.0, "y": 1.0}, abs=1e-9)
    assert values["sr"].end.model_dump() == pytest.approx({"x": -3.0, "y": 1.0}, abs=1e-9)

    reflected_circle = next(obj for obj in document.objects if obj.id == "cr2")
    assert reflected_circle.kind == "circle"
    assert values["cr2"].type == "circle"
    assert values["cr2"].center.model_dump() == pytest.approx({"x": -1.0, "y": -1.0}, abs=1e-9)
    assert values["cr2"].radius == pytest.approx(2.0, abs=1e-9)


def test_rotation_can_transform_a_segment_and_circle() -> None:
    script = "\n".join(
        [
            "A = Point(1, 1)",
            "B = Point(3, 1)",
            "center = Point(0, 0)",
            "s = Segment(A, B)",
            "sr = Rotation(s, center, 90)",
            "cr = Circle(A, B)",
            "cr2 = Rotation(cr, center, 90)",
        ]
    )
    document, values = evaluate_script(script)

    rotated_segment = next(obj for obj in document.objects if obj.id == "sr")
    assert rotated_segment.kind == "segment"
    assert values["sr"].type == "segment"
    assert values["sr"].start.model_dump() == pytest.approx({"x": -1.0, "y": 1.0}, abs=1e-9)
    assert values["sr"].end.model_dump() == pytest.approx({"x": -1.0, "y": 3.0}, abs=1e-9)

    rotated_circle = next(obj for obj in document.objects if obj.id == "cr2")
    assert rotated_circle.kind == "circle"
    assert values["cr2"].type == "circle"
    assert values["cr2"].center.model_dump() == pytest.approx({"x": -1.0, "y": 1.0}, abs=1e-9)
    assert values["cr2"].radius == pytest.approx(2.0, abs=1e-9)


def test_translation_can_transform_a_segment_circle_and_polygon() -> None:
    script = "\n".join(
        [
            "A = Point(1, 1)",
            "B = Point(3, 1)",
            "C = Point(1, 3)",
            "fromP = Point(0, 0)",
            "toP = Point(2, -1)",
            "s = Segment(A, B)",
            "sr = Translation(s, fromP, toP)",
            "cr = Circle(A, B)",
            "cr2 = Translation(cr, fromP, toP)",
            "poly = Polygon(A, B, C)",
            "poly2 = Translation(poly, fromP, toP)",
        ]
    )
    document, values = evaluate_script(script)

    translated_segment = next(obj for obj in document.objects if obj.id == "sr")
    assert translated_segment.kind == "segment"
    assert values["sr"].type == "segment"
    assert values["sr"].start.model_dump() == pytest.approx({"x": 3.0, "y": 0.0}, abs=1e-9)
    assert values["sr"].end.model_dump() == pytest.approx({"x": 5.0, "y": 0.0}, abs=1e-9)

    translated_circle = next(obj for obj in document.objects if obj.id == "cr2")
    assert translated_circle.kind == "circle"
    assert values["cr2"].type == "circle"
    assert values["cr2"].center.model_dump() == pytest.approx({"x": 3.0, "y": 0.0}, abs=1e-9)
    assert values["cr2"].radius == pytest.approx(2.0, abs=1e-9)

    translated_polygon = next(obj for obj in document.objects if obj.id == "poly2")
    assert translated_polygon.kind == "polygon"
    assert values["poly2"].type == "polygon"
    assert [vertex.model_dump() for vertex in values["poly2"].vertices] == pytest.approx(
        [{"x": 3.0, "y": 0.0}, {"x": 5.0, "y": 0.0}, {"x": 3.0, "y": 2.0}],
        abs=1e-9,
    )


def test_midpoint_from_inline_coordinates() -> None:
    document, values = evaluate_script("M = Midpoint((0, 0), (4, 2))")

    assert len(document.objects) == 3
    mid_val = values["M"]
    assert mid_val.type == "point"
    assert mid_val.x == pytest.approx(2.0)
    assert mid_val.y == pytest.approx(1.0)


def test_inline_point_ids_do_not_collide_with_existing_labels() -> None:
    # A, B, C already used — auto labels should start at D.
    script = "A = Point(0,0)\nB = Point(1,0)\nC = Point(2,0)\ns = Segment((3,0),(4,0))"
    document, _values = evaluate_script(script)

    auto_ids = {obj.id for obj in document.objects if obj.id not in ("A", "B", "C", "s")}
    assert auto_ids.isdisjoint({"A", "B", "C", "s"})
    # Labels must be unique.
    all_ids = [obj.id for obj in document.objects]
    assert len(all_ids) == len(set(all_ids))


def test_inline_point_ids_do_not_collide_with_each_other() -> None:
    # Both inline points in the same statement must get distinct labels.
    script = "s = Segment((0, 0), (1, 1))"
    document, _values = evaluate_script(script)

    point_objects = [obj for obj in document.objects if obj.kind == "point"]
    point_ids = [obj.id for obj in point_objects]
    assert len(point_ids) == len(set(point_ids)), "Inline point ids must be unique"


def test_coordinate_comma_is_not_split_as_top_level_argument() -> None:
    """(1, 2) must be treated as a single argument, not two."""
    # If the comma inside the tuple were split, we'd get arity 3 → invalid_arity error.
    document, _values = evaluate_script("s = Segment((1, 2), (3, 4))")
    assert len(document.objects) == 3  # 2 inline points + segment


def test_coordinate_tuple_in_line_position_raises_error() -> None:
    """A coordinate tuple cannot be auto-desugared to a line."""
    script = "A = Point(0, 0)\nB = Point(1, 0)\nAB = Line(A, B)\np = ParallelLine(A, (1, 0))"

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    # The token "(1, 0)" is not a valid identifier for a line argument.
    diagnostic = error_info.value.diagnostic
    assert diagnostic.code == "expected_reference"
    assert diagnostic.line == 4


def test_parallel_line_with_inline_point_coordinate() -> None:
    """ParallelLine should accept an inline (x,y) for its point argument."""
    script = "A = Point(0, 0)\nB = Point(1, 0)\nAB = Line(A, B)\np = ParallelLine((0, 3), AB)"
    document, values = evaluate_script(script)

    # A, B, auto-point, AB, p = 5 objects.
    assert len(document.objects) == 5
    assert values["p"].type == "line"


def test_script_with_inline_coordinates_is_deterministic() -> None:
    """Running the same script twice must produce identical object ids."""
    script = "s = Segment((1, 2), (3, 4))"
    doc1, _ = evaluate_script(script, document_id="d1")
    doc2, _ = evaluate_script(script, document_id="d2")

    ids1 = [obj.id for obj in doc1.objects]
    ids2 = [obj.id for obj in doc2.objects]
    assert ids1 == ids2


def test_generic_intersection_builds_equilateral_triangle_without_manual_coordinates() -> None:
    script = """A = Point(0,0)
B = Point(4,0)
cA = Circle(A,B)
cB = Circle(B,A)
C = Intersection(cA,cB,upper)
AB = Segment(A,B)
AC = Segment(A,C)
BC = Segment(B,C)"""

    document, values = evaluate_script(script)

    assert document.objects[4].definition.selector == "upper"
    assert values["C"].type == "point"
    assert values["C"].x == pytest.approx(2)
    assert values["C"].y == pytest.approx(3.464101615)


def test_generic_intersection_rejects_ambiguous_direction() -> None:
    script = """A = Point(0,0)
B = Point(4,0)
cA = Circle(A,B)
cB = Circle(B,A)
C = Intersection(cA,cB,left)"""

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    assert error_info.value.diagnostic.code == "ambiguous_selector"
    assert error_info.value.diagnostic.line == 5


def test_legacy_numeric_intersection_script_remains_supported() -> None:
    script = """A = Point(0,0)
B = Point(4,0)
cA = Circle(A,B)
cB = Circle(B,A)
C = IntersectionCC(cA,cB,1)"""

    document, values = evaluate_script(script)

    assert document.objects[-1].definition.index == 1
    assert document.objects[-1].definition.selector is None
    assert values["C"].type == "point"


def test_numeric_homothety_scales_a_segment_and_preserves_legacy_point_field() -> None:
    script = """O = Point(0, 0)
A = Point(1, 2)
B = Point(3, 2)
S = Segment(A, B)
HS = Homothety(O, S, -2)"""

    document, values = evaluate_script(script)

    scaled = document.objects[-1]
    assert scaled.kind == "segment"
    assert scaled.definition.type == "homothety_scalar"
    assert scaled.definition.object_id == "S"
    assert values["HS"].model_dump() == {"type": "segment", "start": {"x": -2.0, "y": -4.0}, "end": {"x": -6.0, "y": -4.0}}

    restored = geometry_document_from_json(
        '{"schemaVersion":1,"id":"legacy","title":"Legacy","objects":['
        '{"id":"O","label":"O","kind":"point","visible":true,"definition":{"type":"free","x":0,"y":0}},'
        '{"id":"P","label":"P","kind":"point","visible":true,"definition":{"type":"free","x":2,"y":0}},'
        '{"id":"H","label":"H","kind":"point","visible":true,"definition":{"type":"homothety_scalar","center":"O","point":"P","ratio":2}}]}'
    )
    assert restored.objects[-1].definition.object_id == "P"


def test_point_ratio_homothety_scales_a_segment() -> None:
    script = """B = Point(0, 0)
A = Point(1, 1)
D = Point(2, -1)
V = Point(3, 0)
S = Segment(A, D)
HP = Homothety(B, S, V)"""

    document, values = evaluate_script(script)

    scaled = document.objects[-1]
    assert scaled.kind == "segment"
    assert scaled.definition.type == "homothety_point"
    assert scaled.definition.object_id == "S"
    assert values["HP"].model_dump() == {
        "type": "segment",
        "start": {"x": 2.0, "y": 2.0},
        "end": {"x": 4.0, "y": -2.0},
    }

    restored = geometry_document_from_json(
        '{"schemaVersion":1,"id":"legacy","title":"Legacy","objects":['
        '{"id":"B","label":"B","kind":"point","visible":true,"definition":{"type":"free","x":0,"y":0}},'
        '{"id":"A","label":"A","kind":"point","visible":true,"definition":{"type":"free","x":1,"y":0}},'
        '{"id":"V","label":"V","kind":"point","visible":true,"definition":{"type":"free","x":2,"y":0}},'
        '{"id":"H","label":"H","kind":"point","visible":true,"definition":'
        '{"type":"homothety_point","center":"B","point":"A","ratioPoint":"V"}}]}'
    )
    assert restored.objects[-1].definition.object_id == "A"


def test_point_ratio_homothety_rejects_non_transformable_object() -> None:
    script = """B = Point(0, 0)
V = Point(2, 0)
f = Function(y = x)
HP = Homothety(B, f, V)"""

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    assert error_info.value.diagnostic.code == "invalid_reference_type"


def test_point_ratio_homothety_zero_ratio_is_undefined_for_non_point() -> None:
    script = """B = Point(0, 0)
A = Point(1, 1)
D = Point(2, -1)
S = Segment(A, D)
HP = Homothety(B, S, B)"""

    document, values = evaluate_script(script)

    assert values["HP"].code == "zero_ratio"


def test_point_ratio_homothety_coincident_reference_point_is_undefined() -> None:
    script = """B = Point(0, 0)
P1 = Point(1, 0)
C = Circle(B, P1)
V = Point(2, 0)
HP = Homothety(B, C, V)"""

    document, values = evaluate_script(script)

    assert values["HP"].code == "coincident_points"


# ─── Anonymous command syntax (no explicit assignment) ─────────────────────────

def test_bare_point_command_creates_auto_labelled_point() -> None:
    """Point(x, y) without an assignment target auto-assigns the first free letter."""
    document, values = evaluate_script("Point(4, 0)")

    assert len(document.objects) == 1
    obj = document.objects[0]
    assert obj.kind == "point"
    assert obj.definition.type == "free"
    assert obj.definition.x == 4.0
    assert obj.definition.y == 0.0
    # Must be a valid identifier label, not empty.
    assert obj.id and obj.label


def test_bare_point_after_named_points_skips_occupied_labels() -> None:
    """Anonymous Point gets the first label not already used by named objects."""
    script = """
A = Point(0, 0)
B = Point(1, 0)
Point(4, 0)
"""
    document, _ = evaluate_script(script)

    auto_point = document.objects[-1]
    assert auto_point.kind == "point"
    assert auto_point.id not in {"A", "B"}
    # Should be "C" — the next available letter.
    assert auto_point.id == "C"


def test_two_bare_point_commands_get_distinct_labels() -> None:
    """Multiple anonymous commands each receive a unique auto-assigned label."""
    script = """
Point(1, 0)
Point(2, 0)
"""
    document, _ = evaluate_script(script)

    ids = [obj.id for obj in document.objects]
    assert len(ids) == len(set(ids)), "Each anonymous point must have a unique label."


def test_bare_point_command_label_avoids_named_targets_in_same_script() -> None:
    """Pre-resolution must not assign a label that a later named statement will claim."""
    script = """
Point(1, 0)
A = Point(0, 0)
"""
    document, _ = evaluate_script(script)

    ids = [obj.id for obj in document.objects]
    assert "A" in ids
    # The anonymous point must have received a different label.
    assert len(set(ids)) == 2


def test_inversion_of_line_not_through_center_is_a_circle() -> None:
    script = """B = Point(0, 0)
U = Point(1, 0)
c1 = Circle(B, U)
E = Point(1, 2)
F = Point(3, 2)
r = Line(E, F)
C1 = Inversion(r, c1)"""

    document, values = evaluate_script(script)

    result = document.objects[-1]
    assert result.kind == "circle"
    assert result.definition.type == "inversion_in_circle"
    assert result.definition.object_id == "r"
    assert values["C1"].model_dump() == {
        "type": "circle",
        "center": {"x": 0.0, "y": 0.25},
        "radius": 0.25,
    }


def test_inversion_of_line_through_center_is_the_same_line() -> None:
    script = """B = Point(0, 0)
U = Point(1, 0)
c1 = Circle(B, U)
E = Point(0, 1)
F = Point(0, 2)
r = Line(E, F)
C1 = Inversion(r, c1)"""

    document, values = evaluate_script(script)

    assert document.objects[-1].kind == "line"
    assert values["C1"].model_dump() == pytest.approx({"type": "line", "a": 1.0, "b": 0.0, "c": 0.0})


def test_inversion_of_circle_not_through_center_is_a_circle() -> None:
    script = """B = Point(0, 0)
U = Point(1, 0)
c1 = Circle(B, U)
G = Point(3, 0)
H = Point(4, 0)
c2 = Circle(G, H)
C2 = Inversion(c2, c1)"""

    document, values = evaluate_script(script)

    assert document.objects[-1].kind == "circle"
    value = values["C2"]
    assert value.type == "circle"
    assert value.center.x == pytest.approx(0.375)
    assert value.center.y == pytest.approx(0.0)
    assert value.radius == pytest.approx(0.125)


def test_inversion_of_circle_through_center_is_a_line() -> None:
    script = """B = Point(0, 0)
U = Point(1, 0)
c1 = Circle(B, U)
K = Point(2, 0)
c2 = Circle(K, B)
L1 = Inversion(c2, c1)"""

    document, values = evaluate_script(script)

    assert document.objects[-1].kind == "line"
    value = values["L1"]
    assert value.type == "line"
    assert value.a == pytest.approx(1.0)
    assert value.b == pytest.approx(0.0)
    assert value.c == pytest.approx(-0.25)


def test_inversion_of_segment_not_collinear_with_center_is_an_arc() -> None:
    script = """B = Point(0, 0)
U = Point(1, 0)
c1 = Circle(B, U)
E = Point(1, 2)
F = Point(3, 2)
s = Segment(E, F)
A1 = Inversion(s, c1)"""

    document, values = evaluate_script(script)

    assert document.objects[-1].kind == "arc"
    assert values["A1"].type == "arc"


def test_inversion_rejects_a_polygon_in_script_grammar() -> None:
    script = """A = Point(0, 0)
B = Point(4, 0)
C = Point(2, 3)
U = Point(1, 0)
c1 = Circle(A, U)
poly = Polygon(A, B, C)
Inv = Inversion(poly, c1)"""

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    assert error_info.value.diagnostic.code == "invalid_reference_type"


def test_inversion_with_a_degenerate_inversion_circle_raises_a_diagnostic() -> None:
    """Regression test: the inversion circle's center is the intersection of
    two parallel lines, so 'Bad' -- and therefore 'c1' -- evaluate to
    UndefinedValue. Inverting a non-point source against such a circle must
    fail with a ConstructionScriptError diagnostic, not an AssertionError."""
    script = """A = Point(0, 0)
B = Point(1, 0)
C = Point(0, 1)
D = Point(1, 1)
l1 = Line(A, B)
l2 = Line(C, D)
Bad = Intersection(l1, l2)
c1 = Circle(Bad, A)
E = Point(1, 2)
F = Point(3, 2)
r = Line(E, F)
Inv = Inversion(r, c1)"""

    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(script)

    assert error_info.value.diagnostic.code == "invalid_argument"
    assert "c1" in error_info.value.diagnostic.message


def test_tangent_command_builds_two_lines() -> None:
    document, _ = evaluate_script(
        "O = Point(0,0)\nR = Point(3,0)\nc = Circle(O, R)\nP = Point(5,0)\nt1 = Tangent(P, c, 1)\nt2 = Tangent(P, c, first)\n",
        document_id="doc", title="t",
    )
    ids = {o.id: o for o in document.objects}
    assert ids["t1"].kind == "line" and ids["t1"].definition.type == "tangent_pc"
    assert ids["t1"].definition.index == 1
    assert ids["t2"].definition.selector == "first"


def test_tangent_command_rejects_bad_arity() -> None:
    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(
            "O=Point(0,0)\nR=Point(3,0)\nc=Circle(O,R)\nP=Point(5,0)\nt=Tangent(P, c)\n",
            document_id="d", title="t",
        )
    assert error_info.value.diagnostic.code == "invalid_arity"


def test_tangent_command_rejects_bad_selector_names_tangent() -> None:
    with pytest.raises(ConstructionScriptError) as error_info:
        evaluate_script(
            "O=Point(0,0)\nR=Point(3,0)\nc=Circle(O,R)\nP=Point(5,0)\nt=Tangent(P, c, bogus)\n",
            document_id="d", title="t",
        )
    assert error_info.value.diagnostic.code == "expected_selector"
    assert "Tangent" in error_info.value.diagnostic.message
    assert "Intersection" not in error_info.value.diagnostic.message


@pytest.mark.parametrize("command,field", [
    ("Ellipse(0,0,0,1,0)", "a"),
    ("Hyperbola(0,0,1,-1,0)", "b"),
    ("Parabola(0,0,1e-10,0)", "p"),
    ("Ellipse(1e10,0,1,1,0)", "x"),
    ("Parabola(0,0,1,-1e10)", "degrees"),
])
def test_invalid_conic_parameters(command: str, field: str) -> None:
    with pytest.raises(ConstructionScriptError) as error:
        evaluate_script(command)
    diagnostic = error.value.diagnostic
    assert diagnostic.code == "invalid_conic"
    assert f"{field}:" in diagnostic.message


def test_conic_rotation_wraps_and_equal_ellipse_axes_are_valid() -> None:
    _, values = evaluate_script("e = Ellipse(0,0,1,1,450)")
    assert values["e"].dx == pytest.approx(0)
    assert values["e"].dy == pytest.approx(1)


def test_conic_requires_explicit_degrees() -> None:
    with pytest.raises(ConstructionScriptError) as error:
        evaluate_script("Parabola(0,0,1)")
    assert error.value.diagnostic.code == "invalid_arity"


def test_conic_tools_recompute_and_recover_after_degeneracy() -> None:
    document, values = evaluate_script("""A = Point(-3,0)
B = Point(3,0)
P = Point(0,4)
e = Ellipse(A,B,P)
D = Directrix(e,2)
L = Line(A,B)
I = Intersection(e,L,1)
""")
    assert values["D"].c == pytest.approx(-25/3)
    assert values["I"].x == pytest.approx(-5)
    graph = GeometryGraph(document)
    invalid = graph.move_free_point("P", 0, 0).values
    assert invalid["e"].code == "degenerate_conic"
    assert invalid["I"].code == "parent_undefined"
    moved = graph.move_free_point("P", 0, 1).values
    assert moved["D"].c == pytest.approx(-10/3)
    assert moved["I"].x == pytest.approx(-(10**0.5))


def test_conic_tools_vertical_major_axis_and_circle() -> None:
    _, values = evaluate_script("""e = Ellipse(1,2,4,5,0)
F = Focus(e,1)
D = Directrix(e,2)
c = Ellipse(1,2,5,5,0)
G = Focus(c,2)
d = Directrix(c,1)
""")
    assert (values["F"].x, values["F"].y) == (1, -1)
    assert values["D"].c == pytest.approx(-2-25/3)
    assert (values["G"].x, values["G"].y) == (1, 2)
    assert values["d"].code == "undefined_conic_element"


@pytest.mark.parametrize(("curve", "height", "x"), [
    ("Ellipse(0,0,5,4,0)", 4, 0),
    ("Ellipse(0,0,5,4,0)", 5, None),
    ("Parabola(0,0,1,0)", 4, 4),
    ("Hyperbola(0,0,3,4,90)", 2, None),
])
def test_single_or_missing_line_conic_intersections(curve, height, x) -> None:
    _, values = evaluate_script(f"""e = {curve}
A = Point(0,{height})
B = Point(1,{height})
L = Line(A,B)
I = Intersection(e,L,1)
J = Intersection(L,e,2)
""")
    if x is None:
        assert values["I"].code == "no_intersection"
    else:
        assert values["I"].x == pytest.approx(x)
        assert values["I"].y == pytest.approx(height)
    assert values["J"].code == "no_intersection"


def test_inline_foci_and_asymptote_parallel_intersections() -> None:
    _, values = evaluate_script("""h = Hyperbola((-5,0), (5,0), (3,0))
L = Line((0,0), (3,4))
M = Line((0,4), (3,8))
I = Intersection(L,h,1)
J = Intersection(M,h,1)
K = Intersection(M,h,2)
""")
    assert values["I"].code == "no_intersection"
    assert values["J"].x == pytest.approx(-3)
    assert values["J"].y == pytest.approx(0)
    assert values["K"].code == "no_intersection"


def test_parabola_recomputes_when_focus_crosses_directrix() -> None:
    document, values = evaluate_script("""A = Point(0,4)
L = Line((-1,0), (1,0))
p = Parabola(A,L)
F = Focus(p,1)
D = Directrix(p,1)
X = Axis(p,2)
""")
    assert values["p"].dy == 1
    assert values["X"].code == "undefined_conic_element"
    graph = GeometryGraph(document)
    assert graph.move_free_point("A", 0, 0).values["p"].code == "degenerate_conic"
    moved = graph.move_free_point("A", 0, -6).values
    assert moved["p"].dy == -1
    assert moved["p"].y == -3
    assert moved["F"].y == -6
    assert moved["D"] == moved["L"]


@pytest.mark.parametrize("curve", ["Parabola(1,2,1,45)", "Ellipse(0,1,1.4142135623730951,1,45)"])
def test_rotated_vertex_tangent_has_only_one_intersection(curve) -> None:
    _, values = evaluate_script(f"""k = {curve}
L = Line((1,2), (0,3))
I = Intersection(L,k,1)
J = Intersection(L,k,2)
""")
    assert values["I"].x == pytest.approx(1)
    assert values["I"].y == pytest.approx(2)
    assert values["J"].code == "no_intersection"

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.geometry.engine import GeometryGraph, GeometryValidationError, evaluate_geometry_document
from app.geometry.models import (
    GeometryDocument,
    geometry_document_from_json,
    geometry_document_to_json,
)
from app.geometry.script import evaluate_script

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "basic-geometry.json"
)


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text())


def dump_values(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value.model_dump(by_alias=True) for key, value in values.items()}


def assert_nested_close(actual: Any, expected: Any) -> None:
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            assert_nested_close(actual[key], expected[key])
    elif isinstance(expected, list):
        assert len(actual) == len(expected)
        for actual_item, expected_item in zip(actual, expected, strict=True):
            assert_nested_close(actual_item, expected_item)
    elif isinstance(expected, float):
        assert actual == pytest.approx(expected)
    else:
        assert actual == expected


def test_shared_document_parses_and_serializes_with_camel_case_fields() -> None:
    fixture = load_fixture()
    document = GeometryDocument.model_validate(fixture["document"])

    serialized = geometry_document_to_json(document)
    restored = geometry_document_from_json(serialized)

    assert restored == document
    serialized_payload = json.loads(serialized)
    assert serialized_payload["schemaVersion"] == 1
    assert serialized_payload["objects"][3]["definition"]["pointA"] == "A"


def test_object_groups_round_trip_with_camel_case_member_ids() -> None:
    payload = {
        "schemaVersion": 1,
        "id": "grouped",
        "title": "Grouped circle",
        "objects": [
            {"id": "A", "label": "A", "kind": "point", "definition": {"type": "free", "x": 0, "y": 0}},
            {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 1, "y": 0}},
            {"id": "c1", "label": "c1", "kind": "circle", "definition": {"type": "center_through_point", "center": "A", "point": "B"}},
        ],
        "groups": [
            {
                "id": "g1",
                "label": "Circle",
                "members": [
                    {"objectId": "A", "role": "input"},
                    {"objectId": "B", "role": "input"},
                    {"objectId": "c1", "role": "primary"},
                ],
            }
        ],
    }

    document = GeometryDocument.model_validate(payload)
    serialized = json.loads(geometry_document_to_json(document))

    assert serialized["schemaVersion"] == 1
    assert serialized["groups"] == payload["groups"]
    assert geometry_document_from_json(json.dumps(serialized)) == document


@pytest.mark.parametrize(
    ("groups", "message"),
    [
        (
            [{"id": "g1", "label": "Circle", "members": [{"objectId": "A", "role": "input"}, {"objectId": "missing", "role": "primary"}]}],
            "must reference an existing object",
        ),
        (
            [{"id": "g1", "label": "Circle", "members": [{"objectId": "A", "role": "input"}, {"objectId": "B", "role": "input"}]}],
            "at least one primary",
        ),
        (
            [{"id": "g1", "label": "Circle", "members": [{"objectId": "A", "role": "primary"}, {"objectId": "A", "role": "input"}]}],
            "member object ids must be unique",
        ),
        (
            [
                {"id": "g1", "label": "First", "members": [{"objectId": "A", "role": "primary"}, {"objectId": "B", "role": "input"}]},
                {"id": "g2", "label": "Second", "members": [{"objectId": "A", "role": "primary"}, {"objectId": "c1", "role": "input"}]},
            ],
            "at most one group",
        ),
    ],
)
def test_invalid_object_groups_are_rejected(groups: list[dict[str, Any]], message: str) -> None:
    payload = {
        "schemaVersion": 1,
        "id": "invalid-group",
        "title": "Invalid group",
        "objects": [
            {"id": "A", "label": "A", "kind": "point", "definition": {"type": "free", "x": 0, "y": 0}},
            {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 1, "y": 0}},
            {"id": "c1", "label": "c1", "kind": "circle", "definition": {"type": "center_through_point", "center": "A", "point": "B"}},
        ],
        "groups": groups,
    }

    with pytest.raises(ValidationError, match=message):
        GeometryDocument.model_validate(payload)


FIXTURES_DIR = Path(__file__).resolve().parents[2] / "shared" / "fixtures"


@pytest.mark.parametrize(
    "fixture_path",
    sorted(FIXTURES_DIR.glob("*.json")),
    ids=lambda path: path.stem,
)
def test_conformance_fixture_values_match_engine(fixture_path: Path) -> None:
    fixture = json.loads(fixture_path.read_text())
    document = GeometryDocument.model_validate(fixture["document"])

    values = dump_values(evaluate_geometry_document(document))

    assert_nested_close(values, fixture["initialValues"])


def test_frontend_polygon_vertex_arc_and_label_offset_round_trip_and_evaluate() -> None:
    payload = {
        "schemaVersion": 1,
        "id": "frontend-contract",
        "title": "Frontend contract",
        "objects": [
            {
                "id": "A",
                "label": "A",
                "kind": "point",
                "style": {"labelOffset": {"x": 8, "y": -6}},
                "definition": {"type": "free", "x": 0, "y": 0},
            },
            {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 4, "y": 0}},
            {"id": "C", "label": "C", "kind": "point", "definition": {"type": "free", "x": 2, "y": 3}},
            {"id": "poly", "label": "poly", "kind": "polygon", "definition": {"type": "polygon", "points": ["A", "B", "C"]}},
            {"id": "V", "label": "V", "kind": "point", "definition": {"type": "polygon_vertex", "polygon": "poly", "index": 1}},
            {"id": "arc", "label": "arc", "kind": "arc", "definition": {"type": "arc_through_points", "pointA": "A", "pointMid": "C", "pointB": "B"}},
        ],
    }

    document = GeometryDocument.model_validate(payload)
    serialized = json.loads(geometry_document_to_json(document))
    values = GeometryGraph(document).values

    assert serialized["objects"][0]["style"]["labelOffset"] == {"x": 8.0, "y": -6.0}
    assert serialized["objects"][3]["definition"]["points"] == ["A", "B", "C"]
    assert "pointIds" not in serialized["objects"][3]["definition"]
    assert values["V"].model_dump() == {"type": "point", "x": 4.0, "y": 0.0}
    assert values["arc"].type == "arc"
    assert values["arc"].model_dump()["mid"] == {"x": 2.0, "y": 3.0}


def test_polygon_vertex_out_of_range_is_undefined() -> None:
    document, values = evaluate_frontend_contract_script("V = Vertex(poly, 3)")

    assert document.objects[-1].definition.type == "polygon_vertex"
    assert values["V"].type == "undefined"
    assert values["V"].code == "vertex_out_of_range"  # type: ignore[union-attr]


def evaluate_frontend_contract_script(last_statement: str):
    return evaluate_script(
        "A = Point(0, 0)\n"
        "B = Point(4, 0)\n"
        "C = Point(2, 3)\n"
        "poly = Polygon(A, B, C)\n"
        f"{last_statement}"
    )


def test_moving_free_point_recomputes_only_transitive_dependants() -> None:
    fixture = load_fixture()
    graph = GeometryGraph(GeometryDocument.model_validate(fixture["document"]))
    move = fixture["move"]

    result = graph.move_free_point(move["pointId"], move["x"], move["y"])
    values = dump_values(result.values)

    assert result.recomputed_object_ids == move["expectedRecomputed"]
    for object_id, expected in move["expectedValues"].items():
        assert_nested_close(values[object_id], expected)
    assert_nested_close(values["c1"], fixture["initialValues"]["c1"])


def test_degenerate_line_and_its_dependants_are_undefined() -> None:
    fixture = load_fixture()
    graph = GeometryGraph(GeometryDocument.model_validate(fixture["document"]))

    result = graph.move_free_point("B", 0, 0)

    assert result.values["l1"].type == "undefined"
    assert result.values["l1"].code == "coincident_points"
    assert result.values["p"].type == "undefined"
    assert result.values["p"].code == "parent_undefined"


def test_invalid_documents_and_derived_point_moves_are_rejected() -> None:
    fixture = load_fixture()
    duplicate = fixture["document"] | {
        "objects": fixture["document"]["objects"]
        + [fixture["document"]["objects"][0]]
    }
    with pytest.raises(ValidationError, match="ids must be unique"):
        GeometryDocument.model_validate(duplicate)

    missing_parent = fixture["document"].copy()
    missing_parent["objects"] = [item.copy() for item in fixture["document"]["objects"]]
    missing_parent["objects"][3]["definition"] = {
        "type": "through_points",
        "pointA": "missing",
        "pointB": "B",
    }
    with pytest.raises(GeometryValidationError, match="missing parent"):
        GeometryGraph(GeometryDocument.model_validate(missing_parent))

    graph = GeometryGraph(GeometryDocument.model_validate(fixture["document"]))
    with pytest.raises(GeometryValidationError, match="not a free point"):
        graph.move_free_point("M", 1, 1)


def test_dependency_cycles_are_rejected() -> None:
    cyclic = {
        "schemaVersion": 1,
        "id": "cyclic",
        "title": "Cyclic lines",
        "objects": [
            {
                "id": "A",
                "label": "A",
                "kind": "point",
                "visible": True,
                "definition": {"type": "free", "x": 0, "y": 0},
            },
            {
                "id": "p",
                "label": "p",
                "kind": "line",
                "visible": True,
                "definition": {"type": "parallel_through", "point": "A", "line": "q"},
            },
            {
                "id": "q",
                "label": "q",
                "kind": "line",
                "visible": True,
                "definition": {"type": "parallel_through", "point": "A", "line": "p"},
            },
        ],
    }

    with pytest.raises(GeometryValidationError, match="Dependency cycle detected"):
        GeometryGraph(GeometryDocument.model_validate(cyclic))


def test_directional_selectors_recompute_from_current_parent_geometry() -> None:
    document = GeometryDocument.model_validate(
        {
            "schemaVersion": 1,
            "id": "dynamic-selector",
            "title": "Dynamic selector",
            "objects": [
                {"id": "A", "label": "A", "kind": "point", "definition": {"type": "free", "x": 0, "y": 0}},
                {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 4, "y": 0}},
                {"id": "cA", "label": "cA", "kind": "circle", "definition": {"type": "center_through_point", "center": "A", "point": "B"}},
                {"id": "cB", "label": "cB", "kind": "circle", "definition": {"type": "center_through_point", "center": "B", "point": "A"}},
                {"id": "C", "label": "C", "kind": "point", "definition": {"type": "intersection_cc", "circleA": "cA", "circleB": "cB", "selector": "upper"}},
            ],
        }
    )
    graph = GeometryGraph(document)

    assert graph.values["C"].type == "point"
    assert graph.values["C"].y > 0  # type: ignore[union-attr]
    moved = graph.move_free_point("B", 0, 4)
    assert moved.values["C"].type == "undefined"
    assert moved.values["C"].code == "ambiguous_selector"  # type: ignore[union-attr]


def test_reflection_models_accept_legacy_point_and_serialize_as_object() -> None:
    document = GeometryDocument.model_validate(
        {
            "schemaVersion": 1,
            "id": "reflection-compat",
            "title": "Reflection compatibility",
            "objects": [
                {"id": "A", "label": "A", "kind": "point", "definition": {"type": "free", "x": 1, "y": 1}},
                {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 0, "y": 0}},
                {"id": "C", "label": "C", "kind": "point", "definition": {"type": "free", "x": 0, "y": 2}},
                {"id": "axis", "label": "axis", "kind": "line", "definition": {"type": "through_points", "pointA": "B", "pointB": "C"}},
                {"id": "R", "label": "R", "kind": "point", "definition": {"type": "reflection_over_line", "point": "A", "line": "axis"}},
            ],
        }
    )

    payload = json.loads(geometry_document_to_json(document))
    assert payload["objects"][-1]["definition"]["object"] == "A"
    assert "point" not in payload["objects"][-1]["definition"]


def test_translation_models_accept_legacy_point_and_serialize_as_object() -> None:
    document = GeometryDocument.model_validate(
        {
            "schemaVersion": 1,
            "id": "translation-compat",
            "title": "Translation compatibility",
            "objects": [
                {"id": "A", "label": "A", "kind": "point", "definition": {"type": "free", "x": 1, "y": 1}},
                {"id": "B", "label": "B", "kind": "point", "definition": {"type": "free", "x": 0, "y": 0}},
                {"id": "C", "label": "C", "kind": "point", "definition": {"type": "free", "x": 2, "y": -1}},
                {"id": "T", "label": "T", "kind": "point", "definition": {"type": "translation", "point": "A", "from": "B", "to": "C"}},
            ],
        }
    )

    payload = json.loads(geometry_document_to_json(document))
    assert payload["objects"][-1]["definition"]["object"] == "A"
    assert "point" not in payload["objects"][-1]["definition"]


def test_point_ratio_homothety_rejects_kind_mismatch() -> None:
    document = geometry_document_from_json(
        '{"schemaVersion":1,"id":"mismatch","title":"Mismatch","objects":['
        '{"id":"B","label":"B","kind":"point","visible":true,"definition":{"type":"free","x":0,"y":0}},'
        '{"id":"A","label":"A","kind":"point","visible":true,"definition":{"type":"free","x":1,"y":0}},'
        '{"id":"D","label":"D","kind":"point","visible":true,"definition":{"type":"free","x":2,"y":1}},'
        '{"id":"S","label":"S","kind":"segment","visible":true,'
        '"definition":{"type":"between_points","pointA":"A","pointB":"D"}},'
        '{"id":"V","label":"V","kind":"point","visible":true,"definition":{"type":"free","x":3,"y":0}},'
        '{"id":"HP","label":"HP","kind":"point","visible":true,'
        '"definition":{"type":"homothety_point","center":"B","object":"S","ratioPoint":"V"}}]}'
    )
    with pytest.raises(GeometryValidationError, match="must keep the scaled kind"):
        GeometryGraph(document)


TRANSFORMATIONS_FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "transformations.json"
)


def test_transformations_fixture_includes_point_ratio_homothety_on_a_segment() -> None:
    fixture = json.loads(TRANSFORMATIONS_FIXTURE_PATH.read_text())
    document = GeometryDocument.model_validate(fixture["document"])
    values = evaluate_geometry_document(document)

    assert values["HP"].model_dump() == {
        "type": "segment",
        "start": {"x": 2.0, "y": 2.0},
        "end": {"x": 4.0, "y": -2.0},
    }


def test_inversion_definition_reads_legacy_point_field() -> None:
    from app.geometry.models import InversionInCircleDefinition

    legacy = InversionInCircleDefinition.model_validate({"point": "P", "circle": "c1"})
    assert legacy.object_id == "P"

    current = InversionInCircleDefinition.model_validate({"object": "r", "circle": "c1"})
    assert current.object_id == "r"

    assert legacy.model_dump(by_alias=True)["object"] == "P"
    assert "point" not in legacy.model_dump(by_alias=True)


def test_inversion_in_circle_accepts_non_point_kinds() -> None:
    from app.geometry.models import InversionInCircle, InversionInCircleDefinition

    circle_result = InversionInCircle(
        id="C1",
        label="C1",
        kind="circle",
        definition=InversionInCircleDefinition(object_id="r", circle="c1"),
    )
    assert circle_result.kind == "circle"

    default_kind = InversionInCircle(
        id="Inv",
        label="Inv",
        definition=InversionInCircleDefinition(object_id="P", circle="c1"),
    )
    assert default_kind.kind == "point"


def test_tangent_requires_exactly_one_index_or_selector() -> None:
    from app.geometry.models import TangentPointCircleDefinition

    TangentPointCircleDefinition(point="P", circle="c", index=1)
    TangentPointCircleDefinition(point="P", circle="c", selector="first")
    with pytest.raises(ValidationError):
        TangentPointCircleDefinition(point="P", circle="c")
    with pytest.raises(ValidationError):
        TangentPointCircleDefinition(point="P", circle="c", index=1, selector="first")


def test_tangent_object_is_a_line() -> None:
    from app.geometry.models import TangentFromPoint, TangentPointCircleDefinition

    obj = TangentFromPoint(
        id="t", label="t", definition=TangentPointCircleDefinition(point="P", circle="c", index=2)
    )
    assert obj.kind == "line"
    assert obj.definition.type == "tangent_pc"


@pytest.mark.parametrize("filename", ["conics.json", "conic_tools.json"])
def test_conic_script_and_json_roundtrip(filename: str) -> None:
    fixture = json.loads((FIXTURES_DIR / filename).read_text())
    document, values = evaluate_script(fixture["script"], document_id="conics", title="Conics")
    assert document.objects == GeometryDocument.model_validate(fixture["document"]).objects
    assert geometry_document_from_json(geometry_document_to_json(document)) == document
    assert_nested_close(dump_values(values), fixture["initialValues"])


@pytest.mark.parametrize("invalid", [True, "1", float("inf"), float("nan"), 1e10, 0])
def test_conic_rejects_invalid_json_dimension(invalid: object) -> None:
    fixture = json.loads((FIXTURES_DIR / "conics.json").read_text())
    fixture["document"]["objects"][0]["definition"]["a"] = invalid
    with pytest.raises(ValidationError):
        GeometryDocument.model_validate(fixture["document"])

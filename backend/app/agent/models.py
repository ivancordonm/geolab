"""Transport-neutral schemas for tools and read-only graph views."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import AliasChoices, Field

from app.geometry.models import (
    ConicLength,
    ConicNumber,
    Coordinate,
    EvaluatedValue,
    GeometryDocument,
    GeometryModel,
    GeometryObject,
    StrokeDash,
)


class GraphObjectView(GeometryModel):
    object: GeometryObject
    parent_ids: tuple[str, ...]
    value: EvaluatedValue


class GraphView(GeometryModel):
    document_id: str
    revision: int = Field(ge=0)
    objects: tuple[GraphObjectView, ...]
    id_map: dict[str, int]
    label_map: dict[str, str]


class ToolDescriptor(GeometryModel):
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    mutates_geometry_state: bool


class ExecuteToolRequest(GeometryModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    document: GeometryDocument | None = None


class ExecuteToolResponse(GeometryModel):
    tool_name: str
    mutates_geometry_state: bool
    output: dict[str, Any]
    document: GeometryDocument


class GraphRequest(GeometryModel):
    document: GeometryDocument | None = None


class GraphResponse(GeometryModel):
    graph: GraphView
    document: GeometryDocument


class EmptyToolInput(GeometryModel):
    pass


class CreatePointInput(GeometryModel):
    object_id: str
    label: str | None = None
    x: float
    y: float


class TwoPointConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point_a: str
    point_b: str


class CircleConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    center: str
    point: str


class PointLineConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point: str
    line: str


class LineLineIntersectionInput(GeometryModel):
    object_id: str
    label: str | None = None
    line_a: str
    line_b: str


class CircleLineIntersectionInput(GeometryModel):
    object_id: str
    label: str | None = None
    circle: str
    line: str
    selector: Literal["first", "second", "left", "right"]


class TangentConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point: str
    circle: str
    selector: Literal["first", "second", "left", "right"]


class CircleCircleIntersectionInput(GeometryModel):
    object_id: str
    label: str | None = None
    circle_a: str
    circle_b: str
    selector: Literal["upper", "lower", "left", "right"]


class ThreePointConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point_a: str
    point_b: str
    point_c: str


class PolygonConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point_ids: list[str]


class RegularPolygonConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point_a: str
    point_b: str
    sides: int


class VectorPolygonConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    anchor: str
    offsets: list[Coordinate]


class SliderConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    min: float
    max: float
    value: float
    step: float


class AngleConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    point_a: str
    vertex: str
    point_b: str


class AreaConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    polygon: str


class SlopeConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    line: str


class CreatePointOnObjectInput(GeometryModel):
    object_id: str
    label: str | None = None
    parent: str


class SourceLineConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    source: str
    line: str


class SourcePointConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    source: str
    center: str


class TranslationConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    source: str
    from_point: str
    to_point: str


class RotationConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    source: str
    center: str
    degrees: float


class HomothetyConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    center: str
    # `point` is the original name, from when only points could be scaled.
    source: str = Field(validation_alias=AliasChoices("source", "point"))
    ratio: float


class HomothetyByPointConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    center: str
    source: str
    ratio_point: str


class CircleByRadiusConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    center: str
    radius: str


class CentralConicConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    x: ConicNumber
    y: ConicNumber
    a: ConicLength
    b: ConicLength
    degrees: ConicNumber = 0


class ParabolaConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    x: ConicNumber
    y: ConicNumber
    p: ConicLength
    degrees: ConicNumber = 0


class FocalConicConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    focus_a: str
    focus_b: str
    point: str


class FocalParabolaConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    focus: str
    line: str


class ConicElementConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    conic: str
    index: Literal[1, 2]


class ConicLineIntersectionInput(GeometryModel):
    object_id: str
    label: str | None = None
    conic: str
    line: str
    index: Literal[1, 2]


class InversionConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    source: str
    circle: str


class FunctionConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    expression: str


class PolygonVertexConstructionInput(GeometryModel):
    object_id: str
    label: str | None = None
    polygon: str
    index: int


class MovePointInput(GeometryModel):
    object_id: str
    x: float
    y: float


class UpdateObjectInput(GeometryModel):
    """Omitted properties keep their current value."""

    object_id: str
    label: str | None = None
    visible: bool | None = None
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    stroke_width: float | None = Field(default=None, ge=0.5, le=20)
    stroke_dash: StrokeDash | None = None


class UpdateSliderInput(GeometryModel):
    """Omitted properties keep their current value."""

    object_id: str
    value: float | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None


class UpdateFunctionInput(GeometryModel):
    object_id: str
    expression: str


class UpdateHomothetyRatioInput(GeometryModel):
    object_id: str
    ratio: float


class DeleteObjectInput(GeometryModel):
    object_id: str


class ValidateConstructionInput(GeometryModel):
    document: GeometryDocument | None = None


class EvaluateScriptToolInput(GeometryModel):
    script: str = Field(min_length=1)
    document_id: str = "script_document"
    title: str = "Script construction"


class MutationToolOutput(GeometryModel):
    revision: int
    created_object: GeometryObject
    created_objects: tuple[GeometryObject, ...] = ()
    graph: GraphView


class UndefinedObjectView(GeometryModel):
    id: str
    code: str
    message: str


class UpdateToolOutput(GeometryModel):
    revision: int
    updated_object: GeometryObject
    undefined_objects: tuple[UndefinedObjectView, ...]
    graph: GraphView


class DeleteToolOutput(GeometryModel):
    revision: int
    deleted_ids: tuple[str, ...]
    graph: GraphView


class ValidationToolOutput(GeometryModel):
    valid: bool
    revision: int
    undefined_objects: tuple[UndefinedObjectView, ...] = ()
    graph: GraphView


class EvaluateScriptToolOutput(GeometryModel):
    revision: int
    document: GeometryDocument
    graph: GraphView


class GetGraphToolOutput(GeometryModel):
    graph: GraphView


class ExportSvgOutput(GeometryModel):
    svg: str


class ExportPngOutput(GeometryModel):
    png_base64: str


class ExportJsonOutput(GeometryModel):
    document_json: str

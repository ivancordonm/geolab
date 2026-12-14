"""Versioned, JSON-serializable geometry construction schemas."""

from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

GEOMETRY_SCHEMA_VERSION = 1


class GeometryModel(BaseModel):
    """Base model using the canonical camelCase JSON contract."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        extra="forbid",
        frozen=True,
    )


StrokeDash: TypeAlias = Literal["solid", "dashed", "dotted"]


class Coordinate(GeometryModel):
    x: float
    y: float


class GeometryStyle(GeometryModel):
    color: str | None = None
    stroke_width: float | None = None
    stroke_dash: StrokeDash | None = None
    label_offset: Coordinate | None = None


class GeometryObjectBase(GeometryModel):
    id: str
    label: str
    visible: bool = True
    style: GeometryStyle | None = None

    @field_validator("id", "label")
    @classmethod
    def value_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


# ─── Existing definitions ───────────────────────────────────────────────────

class FreePointDefinition(GeometryModel):
    type: Literal["free"] = "free"
    x: float
    y: float


class LineThroughPointsDefinition(GeometryModel):
    type: Literal["through_points"] = "through_points"
    point_a: str
    point_b: str


class SegmentBetweenPointsDefinition(GeometryModel):
    type: Literal["between_points"] = "between_points"
    point_a: str
    point_b: str


class CircleByCenterPointDefinition(GeometryModel):
    type: Literal["center_through_point"] = "center_through_point"
    center: str
    point: str


class CircleByCenterRadiusDefinition(GeometryModel):
    type: Literal["center_radius"] = "center_radius"
    center: str
    radius: str


class MidpointDefinition(GeometryModel):
    type: Literal["midpoint"] = "midpoint"
    point_a: str
    point_b: str


class PolygonVertexDefinition(GeometryModel):
    type: Literal["polygon_vertex"] = "polygon_vertex"
    polygon: str
    index: int = Field(ge=0)


class ParallelLineDefinition(GeometryModel):
    type: Literal["parallel_through"] = "parallel_through"
    point: str
    line: str


class PerpendicularLineDefinition(GeometryModel):
    type: Literal["perpendicular_through"] = "perpendicular_through"
    point: str
    line: str


# ─── New: point on object ───────────────────────────────────────────────────

class PointOnLineDefinition(GeometryModel):
    type: Literal["on_line"] = "on_line"
    line: str
    t: float


class PointOnSegmentDefinition(GeometryModel):
    type: Literal["on_segment"] = "on_segment"
    segment: str
    t: float


class PointOnCircleDefinition(GeometryModel):
    type: Literal["on_circle"] = "on_circle"
    circle: str
    angle: float


class PointOnArcDefinition(GeometryModel):
    type: Literal["on_arc"] = "on_arc"
    arc: str
    angle: float


# ─── New: intersections ─────────────────────────────────────────────────────

class IntersectionLLDefinition(GeometryModel):
    type: Literal["intersection_ll"] = "intersection_ll"
    line_a: str
    line_b: str


class IntersectionLCDefinition(GeometryModel):
    type: Literal["intersection_lc"] = "intersection_lc"
    line: str
    circle: str
    index: Literal[1, 2] | None = None
    selector: Literal["first", "second", "left", "right"] | None = None

    @model_validator(mode="after")
    def exactly_one_solution_selector(self) -> IntersectionLCDefinition:
        if (self.index is None) == (self.selector is None):
            raise ValueError("intersection_lc requires exactly one of index or selector")
        return self


class IntersectionCCDefinition(GeometryModel):
    type: Literal["intersection_cc"] = "intersection_cc"
    circle_a: str
    circle_b: str
    index: Literal[1, 2] | None = None
    selector: Literal["upper", "lower", "left", "right"] | None = None

    @model_validator(mode="after")
    def exactly_one_solution_selector(self) -> IntersectionCCDefinition:
        if (self.index is None) == (self.selector is None):
            raise ValueError("intersection_cc requires exactly one of index or selector")
        return self


class TangentPointCircleDefinition(GeometryModel):
    type: Literal["tangent_pc"] = "tangent_pc"
    point: str
    circle: str
    index: Literal[1, 2] | None = None
    selector: Literal["first", "second", "left", "right"] | None = None

    @model_validator(mode="after")
    def exactly_one_solution_selector(self) -> TangentPointCircleDefinition:
        if (self.index is None) == (self.selector is None):
            raise ValueError("tangent_pc requires exactly one of index or selector")
        return self


# ─── New: bisectors and circumcircle ───────────────────────────────────────

class PerpendicularBisectorDefinition(GeometryModel):
    type: Literal["perpendicular_bisector"] = "perpendicular_bisector"
    point_a: str
    point_b: str


class AngleBisectorDefinition(GeometryModel):
    type: Literal["angle_bisector"] = "angle_bisector"
    arm_a: str
    vertex: str
    arm_b: str


class CircumscribedDefinition(GeometryModel):
    type: Literal["circumscribed"] = "circumscribed"
    point_a: str
    point_b: str
    point_c: str


# ─── New: transformations ───────────────────────────────────────────────────

class ReflectionOverLineDefinition(GeometryModel):
    type: Literal["reflection_over_line"] = "reflection_over_line"
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    line: str


class ReflectionOverPointDefinition(GeometryModel):
    type: Literal["reflection_over_point"] = "reflection_over_point"
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    center: str


class HomothetyScalarDefinition(GeometryModel):
    type: Literal["homothety_scalar"] = "homothety_scalar"
    center: str
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    ratio: float


class HomothetyPointDefinition(GeometryModel):
    type: Literal["homothety_point"] = "homothety_point"
    center: str
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    ratio_point: str


class InversionInCircleDefinition(GeometryModel):
    type: Literal["inversion_in_circle"] = "inversion_in_circle"
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    circle: str


class TranslationDefinition(GeometryModel):
    type: Literal["translation"] = "translation"
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    from_: str = Field(alias="from")
    to: str

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        extra="forbid",
        frozen=True,
    )


class RotationDefinition(GeometryModel):
    type: Literal["rotation"] = "rotation"
    object_id: str = Field(
        validation_alias=AliasChoices("object", "point"),
        serialization_alias="object",
    )
    center: str
    degrees: float


class ArcThroughPointsDefinition(GeometryModel):
    type: Literal["arc_through_points"] = "arc_through_points"
    point_a: str
    point_mid: str
    point_b: str


ConicNumber = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-1e9, le=1e9)]
ConicLength = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=1e-9, le=1e9)]


class ConicPlacement(GeometryModel):
    x: ConicNumber
    y: ConicNumber
    degrees: ConicNumber


class CentralConicDefinition(ConicPlacement):
    type: Literal["ellipse", "hyperbola"]
    a: ConicLength
    b: ConicLength


class ParabolaDefinition(ConicPlacement):
    type: Literal["parabola"]
    p: ConicLength


class FunctionExpressionDefinition(GeometryModel):
    type: Literal["function_expression"] = "function_expression"
    expression: str


# ─── Object classes ─────────────────────────────────────────────────────────

class Point(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: FreePointDefinition


class Line(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: LineThroughPointsDefinition


class Segment(GeometryObjectBase):
    kind: Literal["segment"] = "segment"
    definition: SegmentBetweenPointsDefinition


class Circle(GeometryObjectBase):
    kind: Literal["circle"] = "circle"
    definition: CircleByCenterPointDefinition | CircleByCenterRadiusDefinition


class Midpoint(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: MidpointDefinition


class PolygonVertexPoint(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: PolygonVertexDefinition


class PointOnLine(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: PointOnLineDefinition


class PointOnSegment(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: PointOnSegmentDefinition


class PointOnCircle(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: PointOnCircleDefinition


class PointOnArc(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: PointOnArcDefinition


class ParallelLine(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: ParallelLineDefinition


class PerpendicularLine(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: PerpendicularLineDefinition


# Intersections

class IntersectionLL(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: IntersectionLLDefinition


class IntersectionLC(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: IntersectionLCDefinition


class IntersectionCC(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: IntersectionCCDefinition


class TangentFromPoint(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: TangentPointCircleDefinition


# Bisectors / circumcircle

class PerpendicularBisectorLine(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: PerpendicularBisectorDefinition


class AngleBisectorLine(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: AngleBisectorDefinition


class CircumscribedCircle(GeometryObjectBase):
    kind: Literal["circle"] = "circle"
    definition: CircumscribedDefinition


# Transformations

class ReflectionOverLine(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: ReflectionOverLineDefinition


class ReflectionOverPoint(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: ReflectionOverPointDefinition


class HomothetyScalar(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: HomothetyScalarDefinition


class HomothetyPoint(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: HomothetyPointDefinition


class InversionInCircle(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "arc"] = "point"
    definition: InversionInCircleDefinition


class TranslatedObject(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: TranslationDefinition


class RotatedObject(GeometryObjectBase):
    kind: Literal["point", "line", "segment", "circle", "polygon"]
    definition: RotationDefinition


class Arc(GeometryObjectBase):
    kind: Literal["arc"] = "arc"
    definition: ArcThroughPointsDefinition


class FocalConicDefinition(GeometryModel):
    type: Literal["ellipse_foci", "hyperbola_foci"]
    focus_a: str
    focus_b: str
    point: str


class FocalParabolaDefinition(GeometryModel):
    type: Literal["parabola_focus"] = "parabola_focus"
    focus: str
    line: str


class IndexedConicDefinition(GeometryModel):
    conic: str
    index: Annotated[int, Field(strict=True, ge=1, le=2)]


class ConicFocusDefinition(IndexedConicDefinition):
    type: Literal["conic_focus"] = "conic_focus"


class ConicLineDefinition(IndexedConicDefinition):
    type: Literal["conic_axis", "conic_directrix"]


class IntersectionConicDefinition(IndexedConicDefinition):
    type: Literal["intersection_conic"] = "intersection_conic"
    line: str


class ConicFocus(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: ConicFocusDefinition


class ConicLine(GeometryObjectBase):
    kind: Literal["line"] = "line"
    definition: ConicLineDefinition


class IntersectionConic(GeometryObjectBase):
    kind: Literal["point"] = "point"
    definition: IntersectionConicDefinition


class Conic(GeometryObjectBase):
    kind: Literal["conic"] = "conic"
    definition: (
        CentralConicDefinition | ParabolaDefinition | FocalConicDefinition | FocalParabolaDefinition
    ) = Field(discriminator="type")


class FunctionGraph(GeometryObjectBase):
    kind: Literal["function"] = "function"
    definition: FunctionExpressionDefinition


# ─── New: polygons ──────────────────────────────────────────────────────────

class PolygonDefinition(GeometryModel):
    """Basic polygon: N ≥ 3 existing point IDs define the vertices in order."""

    type: Literal["polygon"] = "polygon"
    point_ids: list[str] = Field(
        validation_alias=AliasChoices("points", "pointIds"),
        serialization_alias="points",
    )


class RegularPolygonDefinition(GeometryModel):
    """Regular polygon: two adjacent vertices + number of sides."""

    type: Literal["regular_polygon"] = "regular_polygon"
    point_a: str
    point_b: str
    sides: int


class VectorPolygonDefinition(GeometryModel):
    """Vector polygon: one anchor point + a list of (dx, dy) offsets.

    Vertices are [anchor, anchor+offset_0, anchor+offset_1, …].
    """

    type: Literal["vector_polygon"] = "vector_polygon"
    anchor: str
    offsets: list[Coordinate]


PolygonVariantDefinition: TypeAlias = PolygonDefinition | RegularPolygonDefinition | VectorPolygonDefinition


class Polygon(GeometryObjectBase):
    kind: Literal["polygon"] = "polygon"
    definition: PolygonVariantDefinition


# ─── Parameters ─────────────────────────────────────────────────────────────

class SliderDefinition(GeometryModel):
    type: Literal["slider"] = "slider"
    min: float
    max: float
    value: float
    step: float


class Slider(GeometryObjectBase):
    kind: Literal["slider"] = "slider"
    definition: SliderDefinition


# ─── Measures ───────────────────────────────────────────────────────────────

class DistanceMeasureDefinition(GeometryModel):
    type: Literal["distance"] = "distance"
    point_a: str
    point_b: str


class AngleMeasureDefinition(GeometryModel):
    type: Literal["angle"] = "angle"
    point_a: str
    vertex: str
    point_b: str


class AreaMeasureDefinition(GeometryModel):
    type: Literal["area"] = "area"
    polygon: str


class SlopeMeasureDefinition(GeometryModel):
    type: Literal["slope"] = "slope"
    line: str


MeasureVariantDefinition: TypeAlias = (
    DistanceMeasureDefinition | AngleMeasureDefinition | AreaMeasureDefinition | SlopeMeasureDefinition
)


class Measure(GeometryObjectBase):
    kind: Literal["measure"] = "measure"
    definition: MeasureVariantDefinition


GeometryObject: TypeAlias = (
    Point
    | Line
    | Segment
    | Circle
    | Midpoint
    | PolygonVertexPoint
    | PointOnLine
    | PointOnSegment
    | PointOnCircle
    | PointOnArc
    | ParallelLine
    | PerpendicularLine
    | IntersectionLL
    | IntersectionLC
    | IntersectionCC
    | TangentFromPoint
    | PerpendicularBisectorLine
    | AngleBisectorLine
    | CircumscribedCircle
    | ReflectionOverLine
    | ReflectionOverPoint
    | HomothetyScalar
    | HomothetyPoint
    | InversionInCircle
    | TranslatedObject
    | RotatedObject
    | Arc
    | Conic
    | ConicFocus
    | ConicLine
    | IntersectionConic
    | FunctionGraph
    | Polygon
    | Slider
    | Measure
)


class GeometryViewport(GeometryModel):
    center_x: float = 0
    center_y: float = 0
    scale: float = Field(default=50, gt=0)


GeometryObjectGroupRole: TypeAlias = Literal["primary", "input", "helper"]


class GeometryObjectGroupMember(GeometryModel):
    object_id: str
    role: GeometryObjectGroupRole

    @field_validator("object_id")
    @classmethod
    def object_id_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class GeometryObjectGroup(GeometryModel):
    id: str
    label: str
    members: list[GeometryObjectGroupMember] = Field(min_length=2)

    @field_validator("id", "label")
    @classmethod
    def value_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def members_must_be_unique_and_include_a_primary(self) -> GeometryObjectGroup:
        member_ids = [member.object_id for member in self.members]
        if len(member_ids) != len(set(member_ids)):
            raise ValueError("geometry group member object ids must be unique")
        if not any(member.role == "primary" for member in self.members):
            raise ValueError("geometry groups must include at least one primary member")
        return self


class GeometryDocument(GeometryModel):
    schema_version: Literal[1] = GEOMETRY_SCHEMA_VERSION
    id: str
    title: str
    objects: list[GeometryObject]
    groups: list[GeometryObjectGroup] = Field(default_factory=list)
    viewport: GeometryViewport | None = None
    metadata: dict[str, str] | None = None

    @field_validator("id")
    @classmethod
    def id_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def ids_and_labels_must_be_unique(self) -> GeometryDocument:
        ids = [item.id for item in self.objects]
        labels = [item.label for item in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("geometry object ids must be unique")
        if len(labels) != len(set(labels)):
            raise ValueError("geometry object labels must be unique")

        group_ids = [group.id for group in self.groups]
        if len(group_ids) != len(set(group_ids)):
            raise ValueError("geometry group ids must be unique")

        object_ids = set(ids)
        grouped_object_ids: set[str] = set()
        for group in self.groups:
            for member in group.members:
                if member.object_id not in object_ids:
                    raise ValueError(
                        f"geometry group member '{member.object_id}' must reference an existing object"
                    )
                if member.object_id in grouped_object_ids:
                    raise ValueError(
                        f"geometry object '{member.object_id}' must belong to at most one group"
                    )
                grouped_object_ids.add(member.object_id)
        return self


class PointValue(GeometryModel):
    type: Literal["point"] = "point"
    x: float
    y: float


class LineValue(GeometryModel):
    type: Literal["line"] = "line"
    a: float
    b: float
    c: float


class SegmentValue(GeometryModel):
    type: Literal["segment"] = "segment"
    start: Coordinate
    end: Coordinate


class CircleValue(GeometryModel):
    type: Literal["circle"] = "circle"
    center: Coordinate
    radius: float


class ArcValue(GeometryModel):
    type: Literal["arc"] = "arc"
    center: Coordinate
    radius: float
    start: Coordinate
    mid: Coordinate
    end: Coordinate


class UndefinedValue(GeometryModel):
    type: Literal["undefined"] = "undefined"
    code: str
    message: str


class PolygonValue(GeometryModel):
    type: Literal["polygon"] = "polygon"
    vertices: list[Coordinate]


class ConicFrame(GeometryModel):
    type: Literal["conic"] = "conic"
    x: float
    y: float
    dx: float
    dy: float


class CentralConicValue(ConicFrame):
    family: Literal["ellipse", "hyperbola"]
    a: float
    b: float


class ParabolaValue(ConicFrame):
    family: Literal["parabola"] = "parabola"
    p: float


class FunctionValue(GeometryModel):
    type: Literal["function"] = "function"
    expression: str


class ScalarValue(GeometryModel):
    type: Literal["scalar"] = "scalar"
    value: float


EvaluatedValue: TypeAlias = (
    PointValue
    | LineValue
    | SegmentValue
    | CircleValue
    | ArcValue
    | PolygonValue
    | CentralConicValue
    | ParabolaValue
    | FunctionValue
    | ScalarValue
    | UndefinedValue
)


def geometry_document_to_json(document: GeometryDocument, *, indent: int | None = 2) -> str:
    """Serialize a document using the shared camelCase JSON representation."""

    return document.model_dump_json(by_alias=True, indent=indent)


def geometry_document_from_json(payload: str) -> GeometryDocument:
    """Parse and structurally validate a shared geometry JSON document."""

    return GeometryDocument.model_validate_json(payload)

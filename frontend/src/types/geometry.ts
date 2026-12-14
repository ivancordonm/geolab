export const GEOMETRY_SCHEMA_VERSION = 1 as const;

export type GeometryObjectId = string;
export type GeometryKind = "point" | "line" | "segment" | "circle" | "polygon" | "arc" | "conic" | "function" | "slider" | "measure";

export type StrokeDash = "solid" | "dashed" | "dotted";

export interface GeometryStyle {
  color?: string;
  strokeWidth?: number;
  strokeDash?: StrokeDash;
  labelOffset?: { x: number; y: number };
}

interface GeometryObjectBase {
  id: GeometryObjectId;
  label: string;
  kind: GeometryKind;
  visible: boolean;
  style?: GeometryStyle;
}

// ─── Existing constructions ────────────────────────────────────────────────

export interface Point extends GeometryObjectBase {
  kind: "point";
  definition: { type: "free"; x: number; y: number };
}

export interface Line extends GeometryObjectBase {
  kind: "line";
  definition: { type: "through_points"; pointA: GeometryObjectId; pointB: GeometryObjectId };
}

export interface Segment extends GeometryObjectBase {
  kind: "segment";
  definition: { type: "between_points"; pointA: GeometryObjectId; pointB: GeometryObjectId };
}

export interface Circle extends GeometryObjectBase {
  kind: "circle";
  definition:
    | { type: "center_through_point"; center: GeometryObjectId; point: GeometryObjectId }
    | { type: "center_radius"; center: GeometryObjectId; radius: GeometryObjectId };
}

export interface Midpoint extends GeometryObjectBase {
  kind: "point";
  definition: { type: "midpoint"; pointA: GeometryObjectId; pointB: GeometryObjectId };
}

export interface PolygonVertexPoint extends GeometryObjectBase {
  kind: "point";
  definition: { type: "polygon_vertex"; polygon: GeometryObjectId; index: number };
}

export interface ParallelLine extends GeometryObjectBase {
  kind: "line";
  definition: { type: "parallel_through"; point: GeometryObjectId; line: GeometryObjectId };
}

export interface PerpendicularLine extends GeometryObjectBase {
  kind: "line";
  definition: { type: "perpendicular_through"; point: GeometryObjectId; line: GeometryObjectId };
}

// ─── Point on object ────────────────────────────────────────────────────────

export interface PointOnLine extends GeometryObjectBase {
  kind: "point";
  definition: { type: "on_line"; line: GeometryObjectId; t: number };
}

export interface PointOnSegment extends GeometryObjectBase {
  kind: "point";
  definition: { type: "on_segment"; segment: GeometryObjectId; t: number };
}

export interface PointOnCircle extends GeometryObjectBase {
  kind: "point";
  definition: { type: "on_circle"; circle: GeometryObjectId; angle: number };
}

export interface PointOnArc extends GeometryObjectBase {
  kind: "point";
  definition: { type: "on_arc"; arc: GeometryObjectId; angle: number };
}

// ─── Intersections ─────────────────────────────────────────────────────────

export interface IntersectionLL extends GeometryObjectBase {
  kind: "point";
  definition: { type: "intersection_ll"; lineA: GeometryObjectId; lineB: GeometryObjectId };
}

export interface IntersectionLC extends GeometryObjectBase {
  kind: "point";
  definition: {
    type: "intersection_lc";
    line: GeometryObjectId;
    circle: GeometryObjectId;
    index?: 1 | 2 | null;
    selector?: "first" | "second" | "left" | "right" | null;
  };
}

export interface IntersectionCC extends GeometryObjectBase {
  kind: "point";
  definition: {
    type: "intersection_cc";
    circleA: GeometryObjectId;
    circleB: GeometryObjectId;
    index?: 1 | 2 | null;
    selector?: "upper" | "lower" | "left" | "right" | null;
  };
}

export interface TangentFromPoint extends GeometryObjectBase {
  kind: "line";
  definition: {
    type: "tangent_pc";
    point: GeometryObjectId;
    circle: GeometryObjectId;
    index?: 1 | 2 | null;
    selector?: "first" | "second" | "left" | "right" | null;
  };
}

// ─── Bisectors and special lines ───────────────────────────────────────────

export interface PerpendicularBisectorLine extends GeometryObjectBase {
  kind: "line";
  definition: { type: "perpendicular_bisector"; pointA: GeometryObjectId; pointB: GeometryObjectId };
}

export interface AngleBisectorLine extends GeometryObjectBase {
  kind: "line";
  definition: { type: "angle_bisector"; armA: GeometryObjectId; vertex: GeometryObjectId; armB: GeometryObjectId };
}

export interface CircumscribedCircle extends GeometryObjectBase {
  kind: "circle";
  definition: { type: "circumscribed"; pointA: GeometryObjectId; pointB: GeometryObjectId; pointC: GeometryObjectId };
}

// ─── Transformations ───────────────────────────────────────────────────────

type ReflectableKind = "point" | "line" | "segment" | "circle" | "polygon";

export interface ReflectionOverLine<K extends ReflectableKind = ReflectableKind> extends GeometryObjectBase {
  kind: K;
  definition: { type: "reflection_over_line"; object: GeometryObjectId; line: GeometryObjectId; point?: GeometryObjectId };
}

export interface ReflectionOverPoint<K extends ReflectableKind = ReflectableKind> extends GeometryObjectBase {
  kind: K;
  definition: { type: "reflection_over_point"; object: GeometryObjectId; center: GeometryObjectId; point?: GeometryObjectId };
}

interface HomothetyScalarForKind<K extends ReflectableKind> extends GeometryObjectBase {
  kind: K;
  /** `point` is retained only to read documents saved before scalar homotheties supported all transformable objects. */
  definition:
    | { type: "homothety_scalar"; center: GeometryObjectId; object: GeometryObjectId; point?: GeometryObjectId; ratio: number }
    | { type: "homothety_scalar"; center: GeometryObjectId; point: GeometryObjectId; object?: GeometryObjectId; ratio: number };
}

export type HomothetyScalar = {
  [K in ReflectableKind]: HomothetyScalarForKind<K>;
}[ReflectableKind];

interface HomothetyPointForKind<K extends ReflectableKind> extends GeometryObjectBase {
  kind: K;
  /** `point` is retained only to read documents saved before point-ratio homotheties supported all transformable objects. */
  definition:
    | { type: "homothety_point"; center: GeometryObjectId; object: GeometryObjectId; point?: GeometryObjectId; ratioPoint: GeometryObjectId }
    | { type: "homothety_point"; center: GeometryObjectId; point: GeometryObjectId; object?: GeometryObjectId; ratioPoint: GeometryObjectId };
}

export type HomothetyPoint = {
  [K in ReflectableKind]: HomothetyPointForKind<K>;
}[ReflectableKind];

export type InversionResultKind = "point" | "line" | "segment" | "circle" | "arc";

/** `point` is retained only to read documents saved before Inversion supported non-point objects. */
export interface InversionInCircle<K extends InversionResultKind = InversionResultKind> extends GeometryObjectBase {
  kind: K;
  definition:
    | { type: "inversion_in_circle"; object: GeometryObjectId; circle: GeometryObjectId; point?: GeometryObjectId }
    | { type: "inversion_in_circle"; point: GeometryObjectId; circle: GeometryObjectId; object?: GeometryObjectId };
}

export interface TranslatedObject<K extends ReflectableKind = ReflectableKind> extends GeometryObjectBase {
  kind: K;
  definition: { type: "translation"; object?: GeometryObjectId; point?: GeometryObjectId; from: GeometryObjectId; to: GeometryObjectId };
}

export interface RotatedObject<K extends ReflectableKind = ReflectableKind> extends GeometryObjectBase {
  kind: K;
  definition: { type: "rotation"; object?: GeometryObjectId; point?: GeometryObjectId; center: GeometryObjectId; degrees: number };
}

export interface Arc extends GeometryObjectBase {
  kind: "arc";
  definition: { type: "arc_through_points"; pointA: GeometryObjectId; pointMid: GeometryObjectId; pointB: GeometryObjectId };
}

/** (x, y) is the center or vertex. Degrees rotate the local +u axis counterclockwise. */
export interface Conic extends GeometryObjectBase {
  kind: "conic";
  definition:
    | { type: "ellipse_foci" | "hyperbola_foci"; focusA: GeometryObjectId; focusB: GeometryObjectId; point: GeometryObjectId }
    | { type: "parabola_focus"; focus: GeometryObjectId; line: GeometryObjectId }
    | ExplicitConicDefinition;
}

export type ExplicitConicDefinition = { x: number; y: number; degrees: number } & (
    | { type: "ellipse" | "hyperbola"; a: number; b: number }
    | { type: "parabola"; p: number }
  );

interface ConicElementDefinition {
  conic: GeometryObjectId;
  index: 1 | 2;
}

export interface ConicFocus extends GeometryObjectBase {
  kind: "point";
  definition: ConicElementDefinition & { type: "conic_focus" };
}

export interface ConicAxis extends GeometryObjectBase {
  kind: "line";
  definition: ConicElementDefinition & { type: "conic_axis" };
}

export interface ConicDirectrix extends GeometryObjectBase {
  kind: "line";
  definition: ConicElementDefinition & { type: "conic_directrix" };
}

export interface IntersectionConic extends GeometryObjectBase {
  kind: "point";
  definition: ConicElementDefinition & { type: "intersection_conic"; line: GeometryObjectId };
}

export interface FunctionGraph extends GeometryObjectBase {
  kind: "function";
  definition: { type: "function_expression"; expression: string };
}

// ─── Polygons ──────────────────────────────────────────────────────────────

export interface Polygon extends GeometryObjectBase {
  kind: "polygon";
  definition:
    | { type: "polygon"; points: GeometryObjectId[] }
    | { type: "regular_polygon"; pointA: GeometryObjectId; pointB: GeometryObjectId; sides: number }
    | { type: "vector_polygon"; anchor: GeometryObjectId; offsets: { x: number; y: number }[] };
}

// ─── Parameters ────────────────────────────────────────────────────────────

export interface Slider extends GeometryObjectBase {
  kind: "slider";
  definition: { type: "slider"; min: number; max: number; value: number; step: number };
}

// ─── Measures ──────────────────────────────────────────────────────────────

export interface Measure extends GeometryObjectBase {
  kind: "measure";
  definition:
    | { type: "distance"; pointA: GeometryObjectId; pointB: GeometryObjectId }
    | { type: "angle"; pointA: GeometryObjectId; vertex: GeometryObjectId; pointB: GeometryObjectId }
    | { type: "area"; polygon: GeometryObjectId }
    | { type: "slope"; line: GeometryObjectId };
}

// ─── Union ─────────────────────────────────────────────────────────────────

export type GeometryObject =
  | Point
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
  | ReflectionOverLine<"point">
  | ReflectionOverLine<"line">
  | ReflectionOverLine<"segment">
  | ReflectionOverLine<"circle">
  | ReflectionOverLine<"polygon">
  | ReflectionOverPoint<"point">
  | ReflectionOverPoint<"line">
  | ReflectionOverPoint<"segment">
  | ReflectionOverPoint<"circle">
  | ReflectionOverPoint<"polygon">
  | HomothetyScalar
  | HomothetyPoint
  | InversionInCircle<"point">
  | InversionInCircle<"line">
  | InversionInCircle<"segment">
  | InversionInCircle<"circle">
  | InversionInCircle<"arc">
  | TranslatedObject<"point">
  | TranslatedObject<"line">
  | TranslatedObject<"segment">
  | TranslatedObject<"circle">
  | TranslatedObject<"polygon">
  | RotatedObject<"point">
  | RotatedObject<"line">
  | RotatedObject<"segment">
  | RotatedObject<"circle">
  | RotatedObject<"polygon">
  | Arc
  | Conic
  | ConicFocus
  | ConicAxis
  | ConicDirectrix
  | IntersectionConic
  | FunctionGraph
  | Polygon
  | Slider
  | Measure;

// ─── Viewport and document ─────────────────────────────────────────────────

export interface GeometryViewport {
  centerX: number;
  centerY: number;
  scale: number;
}

export type GeometryGroupMemberRole = "primary" | "input" | "helper";

export interface GeometryObjectGroup {
  id: string;
  label: string;
  members: Array<{
    objectId: GeometryObjectId;
    role: GeometryGroupMemberRole;
  }>;
}

export interface GeometryDocument {
  schemaVersion: typeof GEOMETRY_SCHEMA_VERSION;
  id: string;
  title: string;
  objects: GeometryObject[];
  groups?: GeometryObjectGroup[];
  viewport?: GeometryViewport;
  metadata?: Record<string, string>;
}

// ─── Evaluated values ──────────────────────────────────────────────────────

export interface PointValue {
  type: "point";
  x: number;
  y: number;
}

export interface LineValue {
  type: "line";
  a: number;
  b: number;
  c: number;
}

export interface SegmentValue {
  type: "segment";
  start: Omit<PointValue, "type">;
  end: Omit<PointValue, "type">;
}

export interface CircleValue {
  type: "circle";
  center: Omit<PointValue, "type">;
  radius: number;
}

export interface ArcValue {
  type: "arc";
  center: Omit<PointValue, "type">;
  radius: number;
  start: Omit<PointValue, "type">;
  mid: Omit<PointValue, "type">;
  end: Omit<PointValue, "type">;
}

export interface UndefinedValue {
  type: "undefined";
  code: string;
  message: string;
}

export interface PolygonValue {
  type: "polygon";
  vertices: { x: number; y: number }[];
}

/** (dx, dy) is the unit direction of +u. For a parabola v² = 4pu. */
export type ConicValue = {
  type: "conic";
  x: number;
  y: number;
  dx: number;
  dy: number;
} & (
  | { family: "ellipse" | "hyperbola"; a: number; b: number }
  | { family: "parabola"; p: number }
);

export interface FunctionValue {
  type: "function";
  expression: string;
}

export interface ScalarValue {
  type: "scalar";
  value: number;
}

export type EvaluatedValue =
  | PointValue
  | LineValue
  | SegmentValue
  | CircleValue
  | ArcValue
  | PolygonValue
  | ConicValue
  | FunctionValue
  | ScalarValue
  | UndefinedValue;

export type EvaluationMap = ReadonlyMap<GeometryObjectId, EvaluatedValue>;

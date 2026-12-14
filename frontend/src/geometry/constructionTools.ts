import type {
  Arc,
  AngleBisectorLine,
  Circle,
  CircleValue,
  CircumscribedCircle,
  EvaluationMap,
  GeometryDocument,
  GeometryObject,
  GeometryObjectGroup,
  HomothetyScalar,
  HomothetyPoint,
  IntersectionCC,
  IntersectionLC,
  IntersectionLL,
  InversionInCircle,
  Line,
  LineValue,
  Midpoint,
  ParallelLine,
  PerpendicularBisectorLine,
  PerpendicularLine,
  PointValue,
  Point,
  PointOnArc,
  PointOnCircle,
  PointOnLine,
  PointOnSegment,
  Polygon,
  ReflectionOverLine,
  ReflectionOverPoint,
  RotatedObject,
  Segment,
  TangentFromPoint,
  TranslatedObject,
} from "../types/geometry";
import type { Coordinate } from "./viewport";
import { GEOMETRY_EPSILON, GeometryGraph } from "./engine";
import {
  angleForPointOnArc,
  angleForPointOnCircle,
  angleOfFromCenter,
  tForPointOnLine,
  tForPointOnSegment,
} from "./evaluators/pointOnObject";
import { nextObjectGroupId } from "./objectGroups";

export type ConstructionTool =
  | "select"
  | "point"
  | "segment"
  | "line"
  | "circle"
  | "midpoint"
  | "parallel"
  | "perpendicular"
  | "intersection"
  | "ellipse"
  | "hyperbola"
  | "parabola"
  | "conic_focus"
  | "conic_axis"
  | "conic_directrix"
  | "perp_bisector"
  | "angle_bisector"
  | "circumcircle"
  | "tangent"
  | "reflect_line"
  | "reflect_point"
  | "homothety"
  | "homothety_scalar"
  | "inversion"
  | "translation"
  | "rotation"
  | "polygon"
  | "regular_polygon"
  | "vector_polygon"
  // UI-only placeholders: construction behavior will be added in a later task.
  | "tetrahedron"
  | "cube"
  | "octahedron"
  | "dodecahedron"
  | "icosahedron";

type LineObject = Extract<GeometryObject, { kind: "line" }>;
type CircleObject = Extract<GeometryObject, { kind: "circle" }>;
type SegmentObject = Extract<GeometryObject, { kind: "segment" }>;
type PolygonObject = Extract<GeometryObject, { kind: "polygon" }>;
type ReflectableObject = Extract<GeometryObject, { kind: "point" | "line" | "segment" | "circle" | "polygon" }>;
type ReflectionObject = ReflectionOverLine | ReflectionOverPoint;
type SourceLineObject = Exclude<LineObject, ReflectionObject | RotatedObject | TranslatedObject | HomothetyScalar | HomothetyPoint | InversionInCircle>;
type SourceCircleObject = Exclude<CircleObject, ReflectionObject | RotatedObject | TranslatedObject | HomothetyScalar | HomothetyPoint | InversionInCircle>;
type SourceSegmentObject = Exclude<SegmentObject, ReflectionObject | RotatedObject | TranslatedObject | HomothetyScalar | HomothetyPoint | InversionInCircle>;
type SourcePolygonObject = Exclude<PolygonObject, ReflectionObject | RotatedObject | TranslatedObject | HomothetyScalar | HomothetyPoint>;

export interface ConstructionToolState {
  activeTool: ConstructionTool;
  selectedObjectIds: readonly string[];
  pointerWorld: Coordinate | null;
  error: string | null;
  /** Number of sides for the regular_polygon tool. */
  regularPolygonSides: number;
  /** Angle in degrees for rotation tool. */
  rotationAngle: number;
  /** Numeric ratio for the scalar homothety tool. */
  homothetyRatio: number;
}

export interface ConstructionToolResult {
  state: ConstructionToolState;
  createdObjects?: readonly GeometryObject[];
  removedObjectIds?: readonly string[];
  selectedObjectId?: string | null;
  createdGroup?: GeometryObjectGroup;
}

export const TOOL_INSTRUCTIONS: Record<ConstructionTool, string> = {
  select: "Select objects. Drag circular free points to move them.",
  point: "Click anywhere on the coordinate plane to create a free point.",
  segment: "Click two points or empty spots to define a segment.",
  line: "Click two distinct points or empty spots to create an infinite line.",
  circle: "Click the center point or an empty spot, then a point on the circle.",
  midpoint: "Click two points or empty spots to construct their midpoint.",
  parallel: "Select a point or click an empty spot, then select an existing line.",
  perpendicular: "Select a point or click an empty spot, then select an existing line.",
  intersection: "Select two lines or circles, or a line and a conic.",
  ellipse: "Select two foci and a point on the ellipse.",
  hyperbola: "Select two foci and a point on the hyperbola.",
  parabola: "Select a focus and its directrix line.",
  conic_focus: "Select a conic to construct its foci.",
  conic_axis: "Select a conic to construct its axes.",
  conic_directrix: "Select a conic to construct its directrices.",
  perp_bisector: "Click two points to draw their perpendicular bisector.",
  angle_bisector: "Click the first arm point, then the vertex, then the second arm point.",
  circumcircle: "Click three points to draw the circumscribed circle.",
  tangent: "Click a point and a circle to draw the two tangent lines.",
  reflect_line: "Select the object to reflect, then select the mirror line.",
  reflect_point: "Select the object to reflect, then select the center of symmetry.",
  homothety: "Click center, then the object to transform, then a point defining the ratio.",
  homothety_scalar: "Select the center, then the object to scale. Set the numeric ratio in the toolbar.",
  inversion: "Select the object to invert, then select the inversion circle.",
  translation: "Select the object to translate, then the start of the translation vector, then the end.",
  rotation: "Click the object to rotate, then select the center of rotation.",
  polygon: "Click 3+ points to define a polygon. Click the first point again or press Enter to close.",
  regular_polygon: "Click two adjacent vertices, then set the number of sides in the toolbar.",
  vector_polygon: "Click an anchor point and then additional vertices; drag the anchor to translate the whole polygon.",
  tetrahedron: "Regular tetrahedron construction will be available soon.",
  cube: "Regular cube construction will be available soon.",
  octahedron: "Regular octahedron construction will be available soon.",
  dodecahedron: "Regular dodecahedron construction will be available soon.",
  icosahedron: "Regular icosahedron construction will be available soon.",
};

type RequiredKind = "point" | "line" | "circle" | "conic" | "intersectable" | "invertible";

const MULTI_STEP_REQUIREMENTS: Partial<Record<ConstructionTool, readonly RequiredKind[]>> = {
  segment: ["point", "point"],
  line: ["point", "point"],
  circle: ["point", "point"],
  midpoint: ["point", "point"],
  parallel: ["point", "line"],
  perpendicular: ["point", "line"],
  intersection: ["intersectable", "intersectable"],
  ellipse: ["point", "point", "point"],
  hyperbola: ["point", "point", "point"],
  parabola: ["point", "line"],
  conic_focus: ["conic"],
  conic_axis: ["conic"],
  conic_directrix: ["conic"],
  perp_bisector: ["point", "point"],
  angle_bisector: ["point", "point", "point"],
  circumcircle: ["point", "point", "point"],
  tangent: ["point", "circle"],
  reflect_line: ["invertible", "line"],
  reflect_point: ["invertible", "point"],
  homothety: ["point", "invertible", "point"],
  homothety_scalar: ["point", "invertible"],
  inversion: ["invertible", "circle"],
  translation: ["invertible", "point", "point"],
  rotation: ["invertible", "point"],
};

function kindMatches(kind: GeometryObject["kind"], required: RequiredKind): boolean {
  if (required === "invertible") {
    return kind === "point" || kind === "line" || kind === "circle" || kind === "segment" || kind === "polygon";
  }
  if (required === "intersectable") return kind === "line" || kind === "circle" || kind === "conic";
  return kind === required;
}

function formatKind(required: RequiredKind): string {
  if (required === "intersectable") return "line, circle, or conic";
  if (required === "invertible") return "point, line, circle, segment, or polygon";
  return required;
}

function toolLabel(tool: ConstructionTool): string {
  const labels: Partial<Record<ConstructionTool, string>> = {
    segment: "Segment",
    line: "Line",
    circle: "Circle",
    midpoint: "Midpoint",
    parallel: "Parallel line",
    perpendicular: "Perpendicular line",
    intersection: "Intersection",
    ellipse: "Ellipse",
    hyperbola: "Hyperbola",
    parabola: "Parabola",
    conic_focus: "Foci",
    conic_axis: "Axes",
    conic_directrix: "Directrices",
    perp_bisector: "Perpendicular bisector",
    angle_bisector: "Angle bisector",
    circumcircle: "Circumcircle",
    tangent: "Tangent lines",
    reflect_line: "Reflection",
    reflect_point: "Reflection",
    homothety: "Homothety",
    homothety_scalar: "Homothety",
    inversion: "Inversion",
    translation: "Translation",
    rotation: "Rotation",
    polygon: "Polygon",
    regular_polygon: "Regular polygon",
    vector_polygon: "Vector polygon",
    tetrahedron: "Tetrahedron",
    cube: "Cube",
    octahedron: "Octahedron",
    dodecahedron: "Dodecahedron",
    icosahedron: "Icosahedron",
  };
  return labels[tool] ?? "Construction";
}

export class ConstructionToolController {
  private vectorPolygonCreatedPointIds = new Set<string>();
  private createdDuringOperationIds: string[] = [];

  private stateValue: ConstructionToolState = {
    activeTool: "select",
    selectedObjectIds: [],
    pointerWorld: null,
    error: null,
    regularPolygonSides: 5,
    rotationAngle: 45,
    homothetyRatio: 1,
  };

  get state(): ConstructionToolState {
    return cloneState(this.stateValue);
  }

  activate(tool: ConstructionTool): ConstructionToolState {
    this.vectorPolygonCreatedPointIds.clear();
    this.createdDuringOperationIds = [];
    this.stateValue = {
      activeTool: tool,
      selectedObjectIds: [],
      pointerWorld: null,
      error: null,
      regularPolygonSides: this.stateValue.regularPolygonSides,
      rotationAngle: this.stateValue.rotationAngle,
      homothetyRatio: this.stateValue.homothetyRatio,
    };
    return this.state;
  }

  cancel(): ConstructionToolResult {
    const removedObjectIds = [...this.createdDuringOperationIds];
    this.vectorPolygonCreatedPointIds.clear();
    this.createdDuringOperationIds = [];
    this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
    return { state: this.state, removedObjectIds };
  }

  setRegularPolygonSides(sides: number): ConstructionToolState {
    if (sides < 3) return this.state;
    this.stateValue = { ...this.stateValue, regularPolygonSides: sides };
    return this.state;
  }

  setRotationAngle(angle: number): ConstructionToolState {
    this.stateValue = { ...this.stateValue, rotationAngle: angle };
    return this.state;
  }

  setHomothetyRatio(ratio: number): ConstructionToolState {
    if (!Number.isFinite(ratio)) return this.state;
    this.stateValue = { ...this.stateValue, homothetyRatio: ratio };
    return this.state;
  }

  /**
   * Finish a variable-arity polygon construction (polygon / vector_polygon).
   * Requires ≥3 accumulated points. For regular_polygon this is automatic.
   */
  finish(document: GeometryDocument): ConstructionToolResult {
    const tool = this.stateValue.activeTool;
    if (tool !== "polygon" && tool !== "vector_polygon") {
      return { state: this.state };
    }
    const selected = [...this.stateValue.selectedObjectIds];
    if (selected.length < 3) {
      return this.fail("Select at least 3 points before closing the polygon.");
    }
    const constructions = createConstruction(tool, selected, document);
    const removedObjectIds = this.vectorPolygonAuxiliaryPointIds(tool, selected);
    const createdGroup = this.finishGroup(tool, constructions, document, removedObjectIds);
    this.vectorPolygonCreatedPointIds.clear();
    this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
    return {
      state: this.state,
      createdObjects: constructions,
      removedObjectIds,
      createdGroup,
      selectedObjectId: constructions[constructions.length - 1]?.id,
    };
  }

  updatePointer(world: Coordinate | null): ConstructionToolState {
    this.stateValue = { ...this.stateValue, pointerWorld: world, error: null };
    return this.state;
  }

  handleCanvasClick(world: Coordinate, document: GeometryDocument): ConstructionToolResult {
    if (this.stateValue.activeTool === "select") {
      return { state: this.state, selectedObjectId: null };
    }

    if (this.stateValue.activeTool === "point") {
      const label = nextPointLabel(document);
      const point: Point = {
        id: label,
        label,
        kind: "point",
        visible: true,
        definition: { type: "free", x: world.x, y: world.y },
      };
      this.stateValue = { ...this.stateValue, error: null };
      return { state: this.state, createdObjects: [point], selectedObjectId: point.id };
    }

    // ─── Variable-arity polygon tools ───────────────────────────────────────
    const activeTool = this.stateValue.activeTool;
    if (activeTool === "polygon" || activeTool === "vector_polygon") {
      const label = nextPointLabel(document);
      const newPoint: Point = { id: label, label, kind: "point", visible: true, definition: { type: "free", x: world.x, y: world.y } };
      this.trackCreated(newPoint.id);
      if (activeTool === "vector_polygon") {
        this.vectorPolygonCreatedPointIds.add(newPoint.id);
      }
      const selected = [...this.stateValue.selectedObjectIds, newPoint.id];
      this.stateValue = { ...this.stateValue, selectedObjectIds: selected, error: null };
      return { state: this.state, createdObjects: [newPoint], selectedObjectId: newPoint.id };
    }

    if (activeTool === "regular_polygon") {
      const label = nextPointLabel(document);
      const newPoint: Point = { id: label, label, kind: "point", visible: true, definition: { type: "free", x: world.x, y: world.y } };
      this.trackCreated(newPoint.id);
      const selected = [...this.stateValue.selectedObjectIds, newPoint.id];
      if (selected.length < 2) {
        this.stateValue = { ...this.stateValue, selectedObjectIds: selected, error: null };
        return { state: this.state, createdObjects: [newPoint], selectedObjectId: newPoint.id };
      }
      const candidateDoc: GeometryDocument = { ...document, objects: [...document.objects, newPoint] };
      const constructions = createConstruction(activeTool, selected, candidateDoc, this.stateValue.regularPolygonSides);
      const createdGroup = this.finishGroup(activeTool, constructions, candidateDoc);
      this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
      return { state: this.state, createdObjects: [newPoint, ...constructions], createdGroup, selectedObjectId: constructions[constructions.length - 1]?.id };
    }

    const requirements = MULTI_STEP_REQUIREMENTS[this.stateValue.activeTool];
    if (requirements === undefined) {
      return { state: this.state };
    }

    const step = this.stateValue.selectedObjectIds.length;
    const requiredKind = requirements[step];

    if (requiredKind !== "point") {
      return this.fail(`Select an existing ${formatKind(requiredKind)} for step ${step + 1}.`);
    }

    const label = nextPointLabel(document);
    const newPoint: Point = {
      id: label,
      label,
      kind: "point",
      visible: true,
      definition: { type: "free", x: world.x, y: world.y },
    };
    this.trackCreated(newPoint.id);

    const selected = [...this.stateValue.selectedObjectIds, newPoint.id];

    if (selected.length < requirements.length) {
      this.stateValue = { ...this.stateValue, selectedObjectIds: selected, error: null };
      return { state: this.state, createdObjects: [newPoint], selectedObjectId: newPoint.id };
    }

    const candidateDoc: GeometryDocument = {
      ...document,
      objects: [...document.objects, newPoint],
    };
    const constructions = createConstruction(
      this.stateValue.activeTool,
      selected,
      candidateDoc,
      this.stateValue.regularPolygonSides,
      this.stateValue.rotationAngle,
      this.stateValue.homothetyRatio,
    );
    const createdGroup = this.finishGroup(this.stateValue.activeTool, constructions, candidateDoc);
    this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
    return {
      state: this.state,
      createdObjects: [newPoint, ...constructions],
      createdGroup,
      selectedObjectId: constructions[constructions.length - 1]?.id,
    };
  }

  handleObjectClick(objectId: string, document: GeometryDocument, world: Coordinate | null = null): ConstructionToolResult {
    const object = document.objects.find((candidate) => candidate.id === objectId);
    if (object === undefined) {
      return this.fail(`Unknown geometry object '${objectId}'.`);
    }
    if (this.stateValue.activeTool === "select") {
      return { state: this.state, selectedObjectId: objectId };
    }
    if (this.stateValue.activeTool === "point") {
      const created = createPointOnObject(object, document, world);
      if (created === null) {
        return { state: this.state };
      }
      this.stateValue = { ...this.stateValue, error: null };
      return { state: this.state, createdObjects: [created], selectedObjectId: created.id };
    }

    // ─── Variable-arity polygon tools ───────────────────────────────────────
    const activeTool2 = this.stateValue.activeTool;
    if (activeTool2 === "polygon" || activeTool2 === "vector_polygon") {
      if (object.kind !== "point") {
        return this.fail("Select a point to add as a polygon vertex.");
      }
      const accumulated = this.stateValue.selectedObjectIds;
      // Close polygon if the user clicks the first vertex again (and ≥3 points).
      if (accumulated.length >= 3 && accumulated[0] === objectId) {
        const constructions = createConstruction(activeTool2, [...accumulated], document);
        const removedObjectIds = this.vectorPolygonAuxiliaryPointIds(activeTool2, accumulated);
        const createdGroup = this.finishGroup(activeTool2, constructions, document, removedObjectIds);
        this.vectorPolygonCreatedPointIds.clear();
        this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
        return {
          state: this.state,
          createdObjects: constructions,
          removedObjectIds,
          createdGroup,
          selectedObjectId: constructions[constructions.length - 1]?.id,
        };
      }
      if (accumulated.includes(objectId)) {
        return this.fail("Point already added. Click the first point to close the polygon.");
      }
      const selected2 = [...accumulated, objectId];
      this.stateValue = { ...this.stateValue, selectedObjectIds: selected2, error: null };
      return { state: this.state, selectedObjectId: objectId };
    }

    if (activeTool2 === "regular_polygon") {
      if (object.kind !== "point") {
        return this.fail("Select a point as a polygon vertex.");
      }
      const selected2 = [...this.stateValue.selectedObjectIds, objectId];
      if (selected2.length < 2) {
        this.stateValue = { ...this.stateValue, selectedObjectIds: selected2, error: null };
        return { state: this.state, selectedObjectId: objectId };
      }
      const constructions = createConstruction(activeTool2, selected2, document, this.stateValue.regularPolygonSides);
      const createdGroup = this.finishGroup(activeTool2, constructions, document);
      this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
      return { state: this.state, createdObjects: constructions, createdGroup, selectedObjectId: constructions[constructions.length - 1]?.id };
    }

    const requirements = MULTI_STEP_REQUIREMENTS[this.stateValue.activeTool];
    if (requirements === undefined) {
      return { state: this.state };
    }
    const step = this.stateValue.selectedObjectIds.length;
    const requiredKind = requirements[step];

    if (!kindMatches(object.kind, requiredKind)) {
      return this.fail(`Select a ${formatKind(requiredKind)} for step ${step + 1}.`);
    }
    if (this.stateValue.activeTool === "intersection" && step === 1) {
      const firstKind = document.objects.find(o => o.id === this.stateValue.selectedObjectIds[0])?.kind;
      if ((firstKind === "conic" && object.kind !== "line") || (object.kind === "conic" && firstKind !== "line")) {
        return this.fail("A conic can only be intersected with a line.");
      }
    }
    if (this.stateValue.activeTool === "homothety_scalar" && step === 1 && this.stateValue.homothetyRatio === 0 && object.kind !== "point") {
      return this.fail("A zero homothety ratio is only supported for points.");
    }
    if (requiredKind === "point" && this.stateValue.selectedObjectIds.includes(objectId)) {
      return this.fail("Select two distinct points.");
    }

    const selected = [...this.stateValue.selectedObjectIds, objectId];
    if (selected.length < requirements.length) {
      this.stateValue = { ...this.stateValue, selectedObjectIds: selected, error: null };
      return { state: this.state, selectedObjectId: objectId };
    }

    const constructions = createConstruction(
      this.stateValue.activeTool,
      selected,
      document,
      this.stateValue.regularPolygonSides,
      this.stateValue.rotationAngle,
      this.stateValue.homothetyRatio,
    );
    const createdGroup = this.finishGroup(this.stateValue.activeTool, constructions, document);
    this.stateValue = { ...this.stateValue, selectedObjectIds: [], pointerWorld: null, error: null };
    return {
      state: this.state,
      createdObjects: constructions,
      createdGroup,
      selectedObjectId: constructions[constructions.length - 1]?.id,
    };
  }

  private fail(message: string): ConstructionToolResult {
    this.stateValue = { ...this.stateValue, error: message };
    return { state: this.state };
  }

  private trackCreated(objectId: string): void {
    if (!this.createdDuringOperationIds.includes(objectId)) this.createdDuringOperationIds.push(objectId);
  }

  private finishGroup(
    tool: ConstructionTool,
    constructions: readonly GeometryObject[],
    document: GeometryDocument,
    removedObjectIds: readonly string[] = [],
  ): GeometryObjectGroup | undefined {
    const removed = new Set(removedObjectIds);
    const inputIds = this.createdDuringOperationIds.filter((id) => !removed.has(id));
    const multiPrimary = tool === "intersection" || tool === "inversion" || tool === "tangent" || tool.startsWith("conic_");
    const primaryIds = new Set(
      multiPrimary
        ? constructions.filter((object) => object.visible).map((object) => object.id)
        : constructions.length > 0 ? [constructions[constructions.length - 1].id] : [],
    );
    const members = [
      ...inputIds.map((objectId) => ({ objectId, role: "input" as const })),
      ...constructions.map((object) => ({
        objectId: object.id,
        role: primaryIds.has(object.id) ? "primary" as const : "helper" as const,
      })),
    ];
    this.createdDuringOperationIds = [];
    if (members.length < 2 || primaryIds.size === 0) return undefined;
    return {
      id: nextObjectGroupId(document),
      label: toolLabel(tool),
      members,
    };
  }

  private vectorPolygonAuxiliaryPointIds(
    tool: ConstructionTool,
    selected: readonly string[],
  ): readonly string[] {
    if (tool !== "vector_polygon") return [];
    return selected
      .slice(1)
      .filter((objectId) => this.vectorPolygonCreatedPointIds.has(objectId));
  }
}

function createConstruction(
  tool: ConstructionTool,
  selected: readonly string[],
  document: GeometryDocument,
  regularPolygonSides = 5,
  rotationAngle = 90,
  homothetyRatio = 1,
): readonly GeometryObject[] {
  const [first, second, third] = selected;

  switch (tool) {
    case "segment": {
      const id = nextObjectId(document, "s");
      const obj: Segment = { id, label: id, kind: "segment", visible: true, definition: { type: "between_points", pointA: first, pointB: second } };
      return [obj];
    }
    case "line": {
      const id = nextObjectId(document, "l");
      const obj: Line = { id, label: id, kind: "line", visible: true, definition: { type: "through_points", pointA: first, pointB: second } };
      return [obj];
    }
    case "circle": {
      const id = nextObjectId(document, "c");
      const obj: Circle = { id, label: id, kind: "circle", visible: true, definition: { type: "center_through_point", center: first, point: second } };
      return [obj];
    }
    case "midpoint": {
      const id = nextObjectId(document, "M");
      const obj: Midpoint = { id, label: id, kind: "point", visible: true, definition: { type: "midpoint", pointA: first, pointB: second } };
      return [obj];
    }
    case "parallel": {
      const id = nextObjectId(document, "p");
      const obj: ParallelLine = { id, label: id, kind: "line", visible: true, definition: { type: "parallel_through", point: first, line: second } };
      return [obj];
    }
    case "perpendicular": {
      const id = nextObjectId(document, "h");
      const obj: PerpendicularLine = { id, label: id, kind: "line", visible: true, definition: { type: "perpendicular_through", point: first, line: second } };
      return [obj];
    }

    case "ellipse":
    case "hyperbola": {
      const id = nextObjectId(document, tool === "ellipse" ? "e" : "h");
      return [{
        id, label: id, kind: "conic", visible: true,
        definition: { type: tool === "ellipse" ? "ellipse_foci" : "hyperbola_foci", focusA: first, focusB: second, point: third },
      }];
    }
    case "parabola": {
      const id = nextObjectId(document, "p");
      return [{ id, label: id, kind: "conic", visible: true, definition: { type: "parabola_focus", focus: first, line: second } }];
    }
    case "conic_focus":
    case "conic_axis":
    case "conic_directrix": {
      const family = document.objects.find(o => o.id === first)?.definition.type;
      const prefix = tool === "conic_focus" ? "F" : tool === "conic_axis" ? "ax" : "d";
      const element = (id: string, index: 1 | 2): GeometryObject => {
        const base = { id, label: id, visible: true };
        const refs = { conic: first, index };
        if (tool === "conic_focus") return { ...base, kind: "point", definition: { type: "conic_focus", ...refs } };
        if (tool === "conic_axis") return { ...base, kind: "line", definition: { type: "conic_axis", ...refs } };
        return { ...base, kind: "line", definition: { type: "conic_directrix", ...refs } };
      };
      const primary = element(nextObjectId(document, prefix), 1);
      if (family === "parabola" || family === "parabola_focus") return [primary];
      return [primary, element(nextObjectId(document, prefix, [primary.id]), 2)];
    }

    case "intersection": {
      const objA = document.objects.find((o) => o.id === first);
      const objB = document.objects.find((o) => o.id === second);
      if (objA === undefined || objB === undefined) {
        throw new Error("Intersection: parent objects not found in document");
      }
      if (objA.kind === "line" && objB.kind === "line") {
        const id = nextObjectId(document, "Q");
        const pt: IntersectionLL = { id, label: id, kind: "point", visible: true, definition: { type: "intersection_ll", lineA: first, lineB: second } };
        return [pt];
      }
      // Allocate both branches so edits can turn a tangent into a secant.
      const id1 = nextObjectId(document, "Q");
      const id2 = nextObjectId(document, "Q", [id1]);
      if (objA.kind === "conic" || objB.kind === "conic") {
        const [conic, line] = objA.kind === "conic" ? [first, second] : [second, first];
        return [id1, id2].map((id, i): GeometryObject => ({
          id, label: id, kind: "point", visible: true,
          definition: { type: "intersection_conic", line, conic, index: i === 0 ? 1 : 2 },
        }));
      }
      if (objA.kind !== "circle" || objB.kind !== "circle") {
        const [lineId, circleId] = objA.kind === "line" ? [first, second] : [second, first];
        const p1: IntersectionLC = { id: id1, label: id1, kind: "point", visible: true, definition: { type: "intersection_lc", line: lineId, circle: circleId, index: 1 } };
        const p2: IntersectionLC = { id: id2, label: id2, kind: "point", visible: true, definition: { type: "intersection_lc", line: lineId, circle: circleId, index: 2 } };
        return [p1, p2];
      }
      const p1: IntersectionCC = { id: id1, label: id1, kind: "point", visible: true, definition: { type: "intersection_cc", circleA: first, circleB: second, index: 1 } };
      const p2: IntersectionCC = { id: id2, label: id2, kind: "point", visible: true, definition: { type: "intersection_cc", circleA: first, circleB: second, index: 2 } };
      return [p1, p2];
    }

    case "tangent": {
      const objA = document.objects.find((o) => o.id === first);
      const objB = document.objects.find((o) => o.id === second);
      if (objA === undefined || objB === undefined) {
        throw new Error("Tangent: parent objects not found in document");
      }
      const pointId = objA.kind === "point" ? first : second;
      const circleId = objA.kind === "circle" ? first : second;
      const id1 = nextObjectId(document, "t");
      const id2 = nextObjectId(document, "t", [id1]);
      const l1: TangentFromPoint = { id: id1, label: id1, kind: "line", visible: true, definition: { type: "tangent_pc", point: pointId, circle: circleId, index: 1 } };
      const l2: TangentFromPoint = { id: id2, label: id2, kind: "line", visible: true, definition: { type: "tangent_pc", point: pointId, circle: circleId, index: 2 } };
      return [l1, l2];
    }

    // ─── New: bisectors / circumcircle ──────────────────────────────────

    case "perp_bisector": {
      const id = nextObjectId(document, "pb");
      const obj: PerpendicularBisectorLine = { id, label: id, kind: "line", visible: true, definition: { type: "perpendicular_bisector", pointA: first, pointB: second } };
      return [obj];
    }
    case "angle_bisector": {
      const id = nextObjectId(document, "ab");
      const obj: AngleBisectorLine = { id, label: id, kind: "line", visible: true, definition: { type: "angle_bisector", armA: first, vertex: second, armB: third } };
      return [obj];
    }
    case "circumcircle": {
      const id = nextObjectId(document, "cc");
      const obj: CircumscribedCircle = { id, label: id, kind: "circle", visible: true, definition: { type: "circumscribed", pointA: first, pointB: second, pointC: third } };
      return [obj];
    }

    // ─── New: reflections ───────────────────────────────────────────────

    case "reflect_line": {
      const id = nextObjectId(document, "rf");
      const source = requireObject(document, first);
      if (!isReflectableObject(source)) {
        throw new Error("Reflection requires a point, line, segment, circle, or polygon");
      }
      return [makeReflectionOverLine(id, first, second, source.kind)];
    }
    case "reflect_point": {
      const id = nextObjectId(document, "rp");
      const source = requireObject(document, first);
      if (!isReflectableObject(source)) {
        throw new Error("Reflection requires a point, line, segment, circle, or polygon");
      }
      return [makeReflectionOverPoint(id, first, second, source.kind)];
    }

    // ─── New: other transformations ─────────────────────────────────────

    case "homothety": {
      const id = nextObjectId(document, "ht");
      const source = requireObject(document, second);
      if (!isReflectableObject(source)) {
        throw new Error("Homothety requires a point, line, segment, circle, or polygon");
      }
      const obj = {
        id,
        label: id,
        kind: source.kind,
        visible: true,
        definition: { type: "homothety_point", center: first, object: second, ratioPoint: third },
      } as HomothetyPoint;
      return [obj];
    }
    case "homothety_scalar": {
      const source = requireObject(document, second);
      if (!isReflectableObject(source)) {
        throw new Error("Homothety requires a point, line, segment, circle, or polygon");
      }
      if (homothetyRatio === 0 && source.kind !== "point") {
        throw new Error("A zero homothety ratio is only supported for points");
      }
      const id = nextObjectId(document, "ht");
      const obj = {
        id,
        label: id,
        kind: source.kind,
        visible: true,
        definition: { type: "homothety_scalar", center: first, object: second, ratio: homothetyRatio },
      } as HomothetyScalar;
      return [obj];
    }
    case "inversion": {
      return createInversionConstruction(document, first, second);
    }
    case "translation": {
      const id = nextObjectId(document, "tr");
      const source = requireObject(document, first);
      if (!isReflectableObject(source)) {
        throw new Error("Translation requires a point, line, segment, circle, or polygon");
      }
      const obj: TranslatedObject = {
        id,
        label: id,
        kind: source.kind,
        visible: true,
        definition: { type: "translation", object: first, from: second, to: third },
      };
      return [obj as GeometryObject];
    }
    case "rotation": {
      const id = nextObjectId(document, "rot");
      const source = requireObject(document, first);
      if (!isReflectableObject(source)) {
        throw new Error("Rotation requires a point, line, segment, circle, or polygon");
      }
      const obj: RotatedObject = {
        id,
        label: id,
        kind: source.kind,
        visible: true,
        definition: { type: "rotation", object: first, center: second, degrees: rotationAngle },
      };
      return [obj as GeometryObject];
    }

    // ─── Polygons ──────────────────────────────────────────────────────────
    case "polygon": {
      const id = nextObjectId(document, "poly");
      const obj: Polygon = {
        id,
        label: id,
        kind: "polygon",
        visible: true,
        definition: { type: "polygon", points: [...selected] },
      };
      return [obj];
    }
    case "regular_polygon": {
      const id = nextObjectId(document, "poly");
      const obj: Polygon = {
        id,
        label: id,
        kind: "polygon",
        visible: true,
        definition: { type: "regular_polygon", pointA: first, pointB: second, sides: regularPolygonSides },
      };
      return [obj];
    }
    case "vector_polygon": {
      // The first selected point is the anchor. We don't know its coords
      // (they live in the document values), so we store a basic polygon here;
      // the evaluation engine converts it to a PolygonValue with relative offsets
      // computed from the document. For the interactive tool we model it as a
      // basic polygon whose anchor is the first clicked point.
      const id = nextObjectId(document, "vpoly");
      // Compute offsets relative to the first (anchor) point using world coords.
      // This requires looking up the point definitions; for free points we can do it directly.
      const anchorObj = document.objects.find((o) => o.id === first);
      if (anchorObj?.kind === "point" && anchorObj.definition.type === "free") {
        const ax = anchorObj.definition.x;
        const ay = anchorObj.definition.y;
        const offsets = selected.slice(1).map((pid) => {
          const pObj = document.objects.find((o) => o.id === pid);
          if (pObj?.kind === "point" && pObj.definition.type === "free") {
            return { x: pObj.definition.x - ax, y: pObj.definition.y - ay };
          }
          return { x: 0, y: 0 };
        });
        const obj: Polygon = { id, label: id, kind: "polygon", visible: true, definition: { type: "vector_polygon", anchor: first, offsets } };
        return [obj];
      }
      // Fallback: basic polygon
      const obj: Polygon = { id, label: id, kind: "polygon", visible: true, definition: { type: "polygon", points: [...selected] } };
      return [obj];
    }

    default:
      throw new Error(`Tool '${tool}' does not create a multi-step construction`);
  }
}

function createInversionConstruction(
  document: GeometryDocument,
  sourceId: string,
  inversionCircleId: string,
): readonly GeometryObject[] {
  const graph = new GeometryGraph(document);
  const source = requireObject(document, sourceId);
  const inversionCircle = requireObject(document, inversionCircleId);
  if (!isSourceCircleObject(inversionCircle)) {
    throw new Error("Inversion requires a circle as the second object");
  }

  const created: GeometryObject[] = [];
  let workingDocument: GeometryDocument = { ...document, objects: [...document.objects] };
  const values = graph.values;
  const inversionCenterId = ensureCircleCenterPoint(
    inversionCircle,
    inversionCircleId,
    values,
    () => workingDocument,
    (object) => pushCreatedObject(object, created, () => workingDocument, (next) => { workingDocument = next; }),
  );
  const currentValues = new GeometryGraph(workingDocument).values;

  switch (source.kind) {
    case "point":
      return [createInversionPoint(workingDocument, sourceId, inversionCircleId)];
    case "line":
      if (!isSourceLineObject(source)) {
        throw new Error("Inversion of reflected lines is not supported by the construction tool");
      }
      return createLineInversion(
        source,
        sourceId,
        inversionCircleId,
        inversionCenterId,
        currentValues,
        created,
        () => workingDocument,
        (object) => pushCreatedObject(object, created, () => workingDocument, (next) => { workingDocument = next; }),
      );
    case "circle":
      if (!isSourceCircleObject(source)) {
        throw new Error("Inversion of reflected circles is not supported by the construction tool");
      }
      return createCircleInversion(
        source,
        sourceId,
        inversionCircleId,
        inversionCenterId,
        currentValues,
        created,
        () => workingDocument,
        (object) => pushCreatedObject(object, created, () => workingDocument, (next) => { workingDocument = next; }),
      );
    case "segment":
      if (!isSourceSegmentObject(source)) {
        throw new Error("Inversion of reflected segments is not supported by the construction tool");
      }
      return createSegmentInversion(source, inversionCircleId, created, currentValues, () => workingDocument, (object) =>
        pushCreatedObject(object, created, () => workingDocument, (next) => { workingDocument = next; }),
      );
    case "polygon":
      if (!isSourcePolygonObject(source)) {
        throw new Error("Inversion of reflected polygons is not supported by the construction tool");
      }
      return createPolygonInversion(source, inversionCircleId, created, currentValues, () => workingDocument, (object) =>
        pushCreatedObject(object, created, () => workingDocument, (next) => { workingDocument = next; }),
      );
  }
  throw new Error("Unsupported inversion source");
}

function createLineInversion(
  source: SourceLineObject,
  sourceId: string,
  inversionCircleId: string,
  inversionCenterId: string,
  values: EvaluationMap,
  created: GeometryObject[],
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): readonly GeometryObject[] {
  const center = requirePointValue(values, inversionCenterId);
  const line = requireLineValue(values, sourceId);
  if (Math.abs(line.a * center.x + line.b * center.y + line.c) <= GEOMETRY_EPSILON) {
    const result: ParallelLine = {
      id: nextObjectId(getDocument(), "ivl"),
      label: nextObjectId(getDocument(), "ivl"),
      kind: "line",
      visible: true,
      definition: { type: "parallel_through", point: inversionCenterId, line: sourceId },
    };
    push(result);
    return created;
  }

  const perpendicular: PerpendicularLine = {
    id: nextObjectId(getDocument(), "ivh"),
    label: nextObjectId(getDocument(), "ivh"),
    kind: "line",
    visible: false,
    definition: { type: "perpendicular_through", point: inversionCenterId, line: sourceId },
  };
  push(perpendicular);
  const foot: IntersectionLL = {
    id: nextObjectId(getDocument(), "ivp"),
    label: nextObjectId(getDocument(), "ivp"),
    kind: "point",
    visible: false,
    definition: { type: "intersection_ll", lineA: sourceId, lineB: perpendicular.id },
  };
  push(foot);
  const invertedFoot = createInversionPoint(getDocument(), foot.id, inversionCircleId, false, "ivp");
  push(invertedFoot);
  const midpoint: Midpoint = {
    id: nextObjectId(getDocument(), "ivm"),
    label: nextObjectId(getDocument(), "ivm"),
    kind: "point",
    visible: true,
    definition: { type: "midpoint", pointA: inversionCenterId, pointB: invertedFoot.id },
  };
  push(midpoint);
  const result: Circle = {
    id: nextObjectId(getDocument(), "ivc"),
    label: nextObjectId(getDocument(), "ivc"),
    kind: "circle",
    visible: true,
    definition: { type: "center_through_point", center: midpoint.id, point: inversionCenterId },
  };
  push(result);
  return created;
}

function createCircleInversion(
  source: SourceCircleObject,
  sourceId: string,
  inversionCircleId: string,
  inversionCenterId: string,
  values: EvaluationMap,
  created: GeometryObject[],
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): readonly GeometryObject[] {
  const sourceCenterId = ensureCircleCenterPoint(
    source,
    sourceId,
    values,
    getDocument,
    push,
  );
  const o = requirePointValue(values, inversionCenterId);
  const c = requirePointValue(new GeometryGraph(getDocument()).values, sourceCenterId);
  const circleValue = requireCircleValue(values, sourceId);
  const centerDistance = Math.hypot(c.x - o.x, c.y - o.y);

  if (centerDistance <= GEOMETRY_EPSILON) {
    const radiusPointId = getCircleRadiusPointId(source);
    const invertedRadiusPoint = createInversionPoint(getDocument(), radiusPointId, inversionCircleId, false, "ivp");
    push(invertedRadiusPoint);
    const result: Circle = {
      id: nextObjectId(getDocument(), "ivc"),
      label: nextObjectId(getDocument(), "ivc"),
      kind: "circle",
      visible: true,
      definition: { type: "center_through_point", center: inversionCenterId, point: invertedRadiusPoint.id },
    };
    push(result);
    return created;
  }

  if (Math.abs(centerDistance - circleValue.radius) <= GEOMETRY_EPSILON) {
    const invertedCenter = createInversionPoint(getDocument(), sourceCenterId, inversionCircleId, false, "ivp");
    push(invertedCenter);
    const midpoint: Midpoint = {
      id: nextObjectId(getDocument(), "ivm"),
      label: nextObjectId(getDocument(), "ivm"),
      kind: "point",
      visible: false,
      definition: { type: "midpoint", pointA: inversionCenterId, pointB: invertedCenter.id },
    };
    push(midpoint);
    const centerLine: Line = {
      id: nextObjectId(getDocument(), "ivl"),
      label: nextObjectId(getDocument(), "ivl"),
      kind: "line",
      visible: false,
      definition: { type: "through_points", pointA: inversionCenterId, pointB: sourceCenterId },
    };
    push(centerLine);
    const result: PerpendicularLine = {
      id: nextObjectId(getDocument(), "ivh"),
      label: nextObjectId(getDocument(), "ivh"),
      kind: "line",
      visible: true,
      definition: { type: "perpendicular_through", point: midpoint.id, line: centerLine.id },
    };
    push(result);
    return created;
  }

  const centerLine: Line = {
    id: nextObjectId(getDocument(), "ivl"),
    label: nextObjectId(getDocument(), "ivl"),
    kind: "line",
    visible: false,
    definition: { type: "through_points", pointA: inversionCenterId, pointB: sourceCenterId },
  };
  push(centerLine);
  const intersection1: IntersectionLC = {
    id: nextObjectId(getDocument(), "ivp"),
    label: nextObjectId(getDocument(), "ivp"),
    kind: "point",
    visible: false,
    definition: { type: "intersection_lc", line: centerLine.id, circle: sourceId, index: 1 },
  };
  push(intersection1);
  const intersection2: IntersectionLC = {
    id: nextObjectId(getDocument(), "ivp"),
    label: nextObjectId(getDocument(), "ivp"),
    kind: "point",
    visible: false,
    definition: { type: "intersection_lc", line: centerLine.id, circle: sourceId, index: 2 },
  };
  push(intersection2);
  const inverted1 = createInversionPoint(getDocument(), intersection1.id, inversionCircleId, false, "ivp");
  push(inverted1);
  const inverted2 = createInversionPoint(getDocument(), intersection2.id, inversionCircleId, false, "ivp");
  push(inverted2);
  const midpoint: Midpoint = {
    id: nextObjectId(getDocument(), "ivm"),
    label: nextObjectId(getDocument(), "ivm"),
    kind: "point",
    visible: false,
    definition: { type: "midpoint", pointA: inverted1.id, pointB: inverted2.id },
  };
  push(midpoint);
  const result: Circle = {
    id: nextObjectId(getDocument(), "ivc"),
    label: nextObjectId(getDocument(), "ivc"),
    kind: "circle",
    visible: true,
    definition: { type: "center_through_point", center: midpoint.id, point: inverted1.id },
  };
  push(result);
  return created;
}

function createSegmentInversion(
  source: SourceSegmentObject,
  inversionCircleId: string,
  created: GeometryObject[],
  values: EvaluationMap,
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): readonly GeometryObject[] {
  return createEdgeInversion(
    source.definition.pointA,
    source.definition.pointB,
    inversionCircleId,
    created,
    values,
    getDocument,
    push,
  );
}

function createPolygonInversion(
  source: SourcePolygonObject,
  inversionCircleId: string,
  created: GeometryObject[],
  values: EvaluationMap,
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): readonly GeometryObject[] {
  const vertexIds = getPolygonVertexPointIds(source, values, getDocument, push);
  for (let index = 0; index < vertexIds.length; index += 1) {
    const startId = vertexIds[index];
    const endId = vertexIds[(index + 1) % vertexIds.length];
    createEdgeInversion(startId, endId, inversionCircleId, created, new GeometryGraph(getDocument()).values, getDocument, push);
  }
  return created;
}

function createEdgeInversion(
  startPointId: string,
  endPointId: string,
  inversionCircleId: string,
  created: GeometryObject[],
  values: EvaluationMap,
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): readonly GeometryObject[] {
  const inversionCircle = requireCircleValue(values, inversionCircleId);
  const startValue = requirePointValue(values, startPointId);
  const endValue = requirePointValue(values, endPointId);
  const center = inversionCircle.center;
  const startIsCenter = isSamePoint(startValue, center);
  const endIsCenter = isSamePoint(endValue, center);

  if (startIsCenter || endIsCenter) {
    throw new Error("Inversion of an edge touching the inversion center requires ray support");
  }

  const start = createInversionPoint(getDocument(), startPointId, inversionCircleId, false, "ivp");
  push(start);
  const end = createInversionPoint(getDocument(), endPointId, inversionCircleId, false, "ivp");
  push(end);

  if (isCollinearWithCenter(startValue, endValue, center)) {
    if (pointOnSegment(center, startValue, endValue)) {
      throw new Error("Inversion of an edge crossing the inversion center requires disconnected-curve support");
    }
    const segment: Segment = {
      id: nextObjectId(getDocument(), "ivs"),
      label: nextObjectId(getDocument(), "ivs"),
      kind: "segment",
      visible: true,
      definition: { type: "between_points", pointA: start.id, pointB: end.id },
    };
    push(segment);
    return created;
  }

  const midpoint: Midpoint = {
    id: nextObjectId(getDocument(), "ivm"),
    label: nextObjectId(getDocument(), "ivm"),
    kind: "point",
    visible: false,
    definition: { type: "midpoint", pointA: startPointId, pointB: endPointId },
  };
  push(midpoint);
  const mid = createInversionPoint(getDocument(), midpoint.id, inversionCircleId, false, "ivp");
  push(mid);
  const arc: Arc = {
    id: nextObjectId(getDocument(), "iva"),
    label: nextObjectId(getDocument(), "iva"),
    kind: "arc",
    visible: true,
    definition: { type: "arc_through_points", pointA: start.id, pointMid: mid.id, pointB: end.id },
  };
  push(arc);
  return created;
}

function getPolygonVertexPointIds(
  source: SourcePolygonObject,
  values: EvaluationMap,
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): string[] {
  if (source.definition.type === "polygon") {
    return [...source.definition.points];
  }

  const polygonValue = values.get(source.id);
  if (polygonValue?.type !== "polygon") {
    throw new Error("Unable to evaluate polygon vertices");
  }

  const vertexIds: string[] = [];
  for (let index = 0; index < polygonValue.vertices.length; index += 1) {
    const object: GeometryObject = {
      id: nextObjectId(getDocument(), "ivv"),
      label: nextObjectId(getDocument(), "ivv"),
      kind: "point",
      visible: false,
      definition: { type: "polygon_vertex", polygon: source.id, index },
    };
    push(object);
    vertexIds.push(object.id);
  }
  return vertexIds;
}

function createInversionPoint(
  document: GeometryDocument,
  pointId: string,
  circleId: string,
  visible = true,
  prefix = "iv",
): InversionInCircle<"point"> {
  const id = nextObjectId(document, prefix);
  return {
    id,
    label: id,
    kind: "point",
    visible,
    definition: { type: "inversion_in_circle", point: pointId, circle: circleId },
  };
}

function ensureCircleCenterPoint(
  circle: SourceCircleObject,
  circleId: string,
  values: EvaluationMap,
  getDocument: () => GeometryDocument,
  push: (object: GeometryObject) => void,
): string {
  switch (circle.definition.type) {
    case "center_through_point":
    case "center_radius":
      return circle.definition.center;
    case "circumscribed":
      break;
  }

  const line1: PerpendicularBisectorLine = {
    id: nextObjectId(getDocument(), "ivpb"),
    label: nextObjectId(getDocument(), "ivpb"),
    kind: "line",
    visible: false,
    definition: {
      type: "perpendicular_bisector",
      pointA: circle.definition.pointA,
      pointB: circle.definition.pointB,
    },
  };
  push(line1);
  const line2: PerpendicularBisectorLine = {
    id: nextObjectId(getDocument(), "ivpb"),
    label: nextObjectId(getDocument(), "ivpb"),
    kind: "line",
    visible: false,
    definition: {
      type: "perpendicular_bisector",
      pointA: circle.definition.pointB,
      pointB: circle.definition.pointC,
    },
  };
  push(line2);
  const center: IntersectionLL = {
    id: nextObjectId(getDocument(), "ivctr"),
    label: nextObjectId(getDocument(), "ivctr"),
    kind: "point",
    visible: false,
    definition: { type: "intersection_ll", lineA: line1.id, lineB: line2.id },
  };
  push(center);
  const centerValue = new GeometryGraph(getDocument()).values.get(center.id);
  if (centerValue?.type !== "point") {
    throw new Error(`Unable to compute center for circle '${circleId}'`);
  }
  return center.id;
}

function requireObject(document: GeometryDocument, objectId: string): GeometryObject {
  const object = document.objects.find((candidate) => candidate.id === objectId);
  if (object === undefined) {
    throw new Error(`Unknown object '${objectId}'`);
  }
  return object;
}

function isReflectableObject(object: GeometryObject): object is ReflectableObject {
  return object.kind === "point" || object.kind === "line" || object.kind === "segment" || object.kind === "circle" || object.kind === "polygon";
}

function isSourceLineObject(object: GeometryObject): object is SourceLineObject {
  return object.kind === "line" && object.definition.type !== "reflection_over_line" && object.definition.type !== "reflection_over_point" && object.definition.type !== "rotation" && object.definition.type !== "translation" && object.definition.type !== "homothety_scalar" && object.definition.type !== "homothety_point";
}

function isSourceCircleObject(object: GeometryObject): object is SourceCircleObject {
  return object.kind === "circle" && object.definition.type !== "reflection_over_line" && object.definition.type !== "reflection_over_point" && object.definition.type !== "rotation" && object.definition.type !== "translation" && object.definition.type !== "homothety_scalar" && object.definition.type !== "homothety_point";
}

function isSourceSegmentObject(object: GeometryObject): object is SourceSegmentObject {
  return object.kind === "segment" && object.definition.type !== "reflection_over_line" && object.definition.type !== "reflection_over_point" && object.definition.type !== "rotation" && object.definition.type !== "translation" && object.definition.type !== "homothety_scalar" && object.definition.type !== "homothety_point";
}

function isSourcePolygonObject(object: GeometryObject): object is SourcePolygonObject {
  return object.kind === "polygon" && object.definition.type !== "reflection_over_line" && object.definition.type !== "reflection_over_point" && object.definition.type !== "rotation" && object.definition.type !== "translation" && object.definition.type !== "homothety_scalar" && object.definition.type !== "homothety_point";
}

function makeReflectionOverLine<K extends ReflectableObject["kind"]>(
  id: string,
  objectId: string,
  lineId: string,
  kind: K,
): Extract<GeometryObject, { definition: { type: "reflection_over_line" }; kind: K }> {
  return {
    id,
    label: id,
    kind,
    visible: true,
    definition: { type: "reflection_over_line", object: objectId, line: lineId },
  } as Extract<GeometryObject, { definition: { type: "reflection_over_line" }; kind: K }>;
}

function makeReflectionOverPoint<K extends ReflectableObject["kind"]>(
  id: string,
  objectId: string,
  centerId: string,
  kind: K,
): Extract<GeometryObject, { definition: { type: "reflection_over_point" }; kind: K }> {
  return {
    id,
    label: id,
    kind,
    visible: true,
    definition: { type: "reflection_over_point", object: objectId, center: centerId },
  } as Extract<GeometryObject, { definition: { type: "reflection_over_point" }; kind: K }>;
}

function pushCreatedObject(
  object: GeometryObject,
  created: GeometryObject[],
  getDocument: () => GeometryDocument,
  setDocument: (document: GeometryDocument) => void,
): void {
  created.push(object);
  setDocument({
    ...getDocument(),
    objects: [...getDocument().objects, object],
  });
}

function requirePointValue(values: EvaluationMap, pointId: string): PointValue {
  const value = values.get(pointId);
  if (value?.type !== "point") {
    throw new Error(`Expected '${pointId}' to evaluate as a point`);
  }
  return value;
}

function requireLineValue(values: EvaluationMap, lineId: string): LineValue {
  const value = values.get(lineId);
  if (value?.type !== "line") {
    throw new Error(`Expected '${lineId}' to evaluate as a line`);
  }
  return value;
}

function requireCircleValue(values: EvaluationMap, circleId: string): CircleValue {
  const value = values.get(circleId);
  if (value?.type !== "circle") {
    throw new Error(`Expected '${circleId}' to evaluate as a circle`);
  }
  return value;
}

function isSamePoint(
  a: { x: number; y: number },
  b: { x: number; y: number },
): boolean {
  return Math.hypot(a.x - b.x, a.y - b.y) <= GEOMETRY_EPSILON;
}

function isCollinearWithCenter(
  start: { x: number; y: number },
  end: { x: number; y: number },
  center: { x: number; y: number },
): boolean {
  const cross =
    (start.x - center.x) * (end.y - center.y) -
    (start.y - center.y) * (end.x - center.x);
  return Math.abs(cross) <= GEOMETRY_EPSILON;
}

function pointOnSegment(
  point: { x: number; y: number },
  start: { x: number; y: number },
  end: { x: number; y: number },
): boolean {
  return (
    point.x >= Math.min(start.x, end.x) - GEOMETRY_EPSILON &&
    point.x <= Math.max(start.x, end.x) + GEOMETRY_EPSILON &&
    point.y >= Math.min(start.y, end.y) - GEOMETRY_EPSILON &&
    point.y <= Math.max(start.y, end.y) + GEOMETRY_EPSILON
  );
}

function getCircleRadiusPointId(circle: SourceCircleObject): string {
  switch (circle.definition.type) {
    case "center_through_point":
      return circle.definition.point;
    case "center_radius":
      throw new Error(
        "This construction requires a circle defined by a point on its circumference, not a scalar radius",
      );
    case "circumscribed":
      return circle.definition.pointA;
  }
}

function createPointOnObject(
  object: GeometryObject,
  document: GeometryDocument,
  world: Coordinate | null,
): GeometryObject | null {
  const values = new GeometryGraph(document).values;
  const value = values.get(object.id);
  const label = nextPointLabel(document);

  if (object.kind === "line" && value?.type === "line") {
    const t = world === null ? 0 : tForPointOnLine(value, world);
    const obj: PointOnLine = { id: label, label, kind: "point", visible: true, definition: { type: "on_line", line: object.id, t } };
    return obj;
  }
  if (object.kind === "segment" && value?.type === "segment") {
    const t = world === null ? 0 : tForPointOnSegment(value, world);
    const obj: PointOnSegment = { id: label, label, kind: "point", visible: true, definition: { type: "on_segment", segment: object.id, t } };
    return obj;
  }
  if (object.kind === "circle" && value?.type === "circle") {
    const angle = world === null ? 0 : angleForPointOnCircle(value, world);
    const obj: PointOnCircle = { id: label, label, kind: "point", visible: true, definition: { type: "on_circle", circle: object.id, angle } };
    return obj;
  }
  if (object.kind === "arc" && value?.type === "arc") {
    const angle = world === null ? angleOfFromCenter(value.center, value.mid) : angleForPointOnArc(value, world);
    const obj: PointOnArc = { id: label, label, kind: "point", visible: true, definition: { type: "on_arc", arc: object.id, angle } };
    return obj;
  }
  return null;
}

function nextPointLabel(document: GeometryDocument): string {
  const occupied = new Set(document.objects.flatMap((object) => [object.id, object.label]));
  for (let code = 65; code <= 90; code += 1) {
    const label = String.fromCharCode(code);
    if (!occupied.has(label)) {
      return label;
    }
  }
  return nextObjectId(document, "P");
}

function nextObjectId(document: GeometryDocument, prefix: string, reserved: readonly string[] = []): string {
  const occupied = new Set(document.objects.flatMap((object) => [object.id, object.label]));
  for (const id of reserved) occupied.add(id);
  let index = 1;
  while (occupied.has(`${prefix}${index}`)) {
    index += 1;
  }
  return `${prefix}${index}`;
}

function cloneState(state: ConstructionToolState): ConstructionToolState {
  return {
    ...state,
    selectedObjectIds: [...state.selectedObjectIds],
    pointerWorld: state.pointerWorld === null ? null : { ...state.pointerWorld },
    regularPolygonSides: state.regularPolygonSides,
  };
}

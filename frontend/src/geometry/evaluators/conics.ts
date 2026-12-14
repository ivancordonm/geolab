import type {
  Conic, ConicAxis, ConicDirectrix, ConicFocus, ConicValue, EvaluatedValue, EvaluationMap,
  ExplicitConicDefinition, IntersectionConic, LineValue, PointValue, UndefinedValue,
} from "../../types/geometry";
import { sortedPair } from "./circles";
import { canonicalLine } from "./lines";
import { GEOMETRY_EPSILON, isUndefined, requirePointValues, requireValue } from "./shared";

type ElementDefinition = (ConicAxis | ConicDirectrix | ConicFocus)["definition"];
type ToolDefinition = Exclude<Conic["definition"], ExplicitConicDefinition>
  | ElementDefinition | IntersectionConic["definition"];

function degenerate(): UndefinedValue {
  return { type: "undefined", code: "degenerate_conic", message: "Degenerate conic" };
}

export function evaluateConicTool(id: string, def: ToolDefinition, values: EvaluationMap): EvaluatedValue {
  switch (def.type) {
    case "ellipse_foci":
    case "hyperbola_foci": {
      const pair = requirePointValues(values, id, [def.focusA, def.focusB]);
      if (isUndefined(pair)) return pair;
      const p = requireValue<PointValue>(values, id, def.point, "point");
      if (isUndefined(p)) return p;
      const [f, g] = pair;
      const length = Math.hypot(g.x - f.x, g.y - f.y);
      if (length <= GEOMETRY_EPSILON) return degenerate();
      const c = length / 2;
      const first = Math.hypot(p.x - f.x, p.y - f.y);
      const second = Math.hypot(p.x - g.x, p.y - g.y);
      const ellipse = def.type === "ellipse_foci";
      const a = (ellipse ? first + second : Math.abs(first - second)) / 2;
      const gap = ellipse ? a - c : c - a;
      if (a <= GEOMETRY_EPSILON || gap <= GEOMETRY_EPSILON) return degenerate();
      const b = Math.sqrt(gap * (a + c));
      if (!Number.isFinite(b) || b <= GEOMETRY_EPSILON) return degenerate();
      return {
        type: "conic", family: ellipse ? "ellipse" : "hyperbola",
        x: (f.x + g.x) / 2, y: (f.y + g.y) / 2, a, b,
        dx: (g.x - f.x) / length, dy: (g.y - f.y) / length,
      };
    }
    case "parabola_focus": {
      const f = requireValue<PointValue>(values, id, def.focus, "point");
      if (isUndefined(f)) return f;
      const line = requireValue<LineValue>(values, id, def.line, "line");
      if (isUndefined(line)) return line;
      const d = line.a * f.x + line.b * f.y + line.c;
      if (!Number.isFinite(d) || Math.abs(d) <= GEOMETRY_EPSILON) return degenerate();
      return {
        type: "conic", family: "parabola",
        x: f.x - d * line.a / 2, y: f.y - d * line.b / 2, p: Math.abs(d) / 2,
        dx: Math.sign(d) * line.a, dy: Math.sign(d) * line.b,
      };
    }
    default: {
      const conic = requireValue<ConicValue>(values, id, def.conic, "conic");
      if (isUndefined(conic)) return conic;
      if (def.type !== "intersection_conic") return element(conic, def);
      const line = requireValue<LineValue>(values, id, def.line, "line");
      return isUndefined(line) ? line : intersect(line, conic, def.index);
    }
  }
}

function element(k: ConicValue, def: ElementDefinition): EvaluatedValue {
  const absent: UndefinedValue = {
    type: "undefined", code: "undefined_conic_element", message: "Conic element is not defined",
  };
  if (k.family === "parabola" && def.index === 2) return absent;
  const swap = k.family === "ellipse" && k.b > k.a;
  const [dx, dy] = swap ? [-k.dy, k.dx] : [k.dx, k.dy];
  if (def.type === "conic_axis") {
    const [a, b] = def.index === 1 ? [-dy, dx] : [dx, dy];
    return canonicalLine(a, b, -(a * k.x + b * k.y));
  }
  let offset: number;
  if (k.family === "parabola") {
    offset = def.type === "conic_focus" ? k.p : -k.p;
  } else {
    const [a, b] = swap ? [k.b, k.a] : [k.a, k.b];
    const c = k.family === "ellipse" ? Math.sqrt((a - b) * (a + b)) : Math.hypot(a, b);
    if (def.type === "conic_directrix" && c === 0) return absent;
    offset = (def.index === 1 ? -1 : 1) * (def.type === "conic_focus" ? c : a * a / c);
  }
  return def.type === "conic_focus"
    ? { type: "point", x: k.x + offset * dx, y: k.y + offset * dy }
    : canonicalLine(dx, dy, -(dx * k.x + dy * k.y + offset));
}

// Relative tolerance for cancellation in the polynomial, not a world-space distance.
const ROUND_OFF = 1e-14;

function intersect(line: LineValue, k: ConicValue, index: 1 | 2): EvaluatedValue {
  const absent: UndefinedValue = {
    type: "undefined", code: "no_intersection", message: "No such line-conic intersection",
  };
  // In the conic frame, parameterize the line by (u,v) = -d(U,V) + t(-V,U).
  // Snap cancellation noise before solving: a rotated vertex tangent has V = d = 0.
  const snap = (n: number, scale = 1) => Math.abs(n) <= ROUND_OFF * scale ? 0 : n;
  const U = snap(line.a * k.dx + line.b * k.dy);
  const V = snap(-line.a * k.dy + line.b * k.dx);
  const ax = line.a * k.x, by = line.b * k.y;
  const d = snap(ax + by + line.c, Math.abs(ax) + Math.abs(by) + Math.abs(line.c));
  const u = -d * U, v = -d * V;
  let A: number, B: number, C: number;
  if (k.family === "parabola") {
    A = U * U;
    B = 2 * v * U + 4 * k.p * V;
    C = v * v - 4 * k.p * u;
  } else {
    const r = 1 / (k.a * k.a), s = (k.family === "ellipse" ? 1 : -1) / (k.b * k.b);
    A = V * V * r + U * U * s;
    B = 2 * (-u * V * r + v * U * s);
    C = u * u * r + v * v * s - 1;
    if (Math.abs(A) <= ROUND_OFF * (V * V * r + U * U * Math.abs(s))) {
      if (Math.abs(d) <= ROUND_OFF) return absent;
      A = 0;
    }
    if (Math.abs(C) <= ROUND_OFF * (1 + u * u * r + v * v * Math.abs(s))) C = 0;
  }
  const point = (t: number) => ({
    x: k.x - d * line.a - t * line.b,
    y: k.y - d * line.b + t * line.a,
  });
  let result: { x: number; y: number };
  if (A === 0) {
    if (index === 2 || B === 0) return absent;
    result = point(-C / B);
  } else {
    const delta = B * B - 4 * A * C;
    const tolerance = ROUND_OFF * (B * B + Math.abs(4 * A * C));
    if (delta < -tolerance) return absent;
    if (Math.abs(delta) <= tolerance) {
      if (index === 2) return absent;
      result = point(-B / (2 * A));
    } else {
      // Recover the smaller root via the product to avoid cancellation.
      const q = -0.5 * (B + (B >= 0 ? 1 : -1) * Math.sqrt(delta));
      const [first, second] = sortedPair(point(q / A), point(C / q));
      result = index === 1 ? first : second;
    }
  }
  if (!Number.isFinite(result.x) || !Number.isFinite(result.y)) return absent;
  return { type: "point", ...result };
}

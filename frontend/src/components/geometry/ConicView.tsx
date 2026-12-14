import type { PointerEventHandler } from "react";

import { worldToScreen, type CanvasSize } from "../../geometry/viewport";
import type { ConicValue, GeometryObject, GeometryViewport } from "../../types/geometry";
import { dashAttrs } from "./dashAttrs";

interface ConicViewProps {
  object: GeometryObject;
  value: ConicValue;
  viewport: GeometryViewport;
  size: CanvasSize;
  selected: boolean;
  onPointerDown?: PointerEventHandler<SVGElement>;
}

function parabolaPath(p: number, radius: number): string {
  // v² = 4pu. The endpoint tangents meet at (-u, 0), giving an exact Bézier.
  const v = Math.min(radius, 2 * Math.sqrt(p * radius));
  const u = v * v / (4 * p);
  return `M ${u} ${-v} Q ${-u} 0 ${u} ${v}`;
}

function hyperbolaPath(a: number, b: number, radius: number): string {
  if (a > radius) return "";
  const limit = Math.min(Math.acosh(radius / a), Math.asinh(radius / b));
  // Sample (a cosh t, b sinh t). The largest perpendicular gap to a
  // chord occurs at its parameter midpoint, where the tangent is parallel.
  const parameters = [-limit];
  function subdivide(start: number, end: number, depth: number) {
    const mid = (start + end) / 2;
    const speed = Math.hypot(a * Math.sinh(mid), b * Math.cosh(mid));
    const gap = a * b * (Math.cosh((end - start) / 2) - 1) / speed;
    if (gap > 0.25 && depth < 12) {
      subdivide(start, mid, depth + 1);
      subdivide(mid, end, depth + 1);
    } else {
      parameters.push(end);
    }
  }
  subdivide(-limit, 0, 0);
  subdivide(0, limit, 0);
  return [-a, a].map((axis) =>
    parameters.map((t, i) => `${i ? "L" : "M"} ${axis * Math.cosh(t)} ${b * Math.sinh(t)}`).join(" "),
  ).join(" ");
}

export function ConicView({ object, value, viewport, size, selected, onPointerDown }: ConicViewProps) {
  const { x, y } = worldToScreen(value, viewport, size);
  const angle = -Math.atan2(value.dy, value.dx) * 180 / Math.PI;
  const { scale } = viewport;
  const width = object.style?.strokeWidth ?? 2.5;
  // Bound both local coordinates by the distance to the farthest canvas corner.
  const radius = Math.hypot(
    Math.max(Math.abs(x), Math.abs(size.width - x)),
    Math.max(Math.abs(y), Math.abs(size.height - y)),
  ) + width;
  const Shape = value.family === "ellipse" ? "ellipse" : "path";
  const shapeProps = value.family === "ellipse"
    ? { rx: value.a * scale, ry: value.b * scale }
    : { d: value.family === "parabola"
      ? parabolaPath(value.p * scale, radius)
      : hyperbolaPath(value.a * scale, value.b * scale, radius) };
  return (
    <g
      data-object-id={object.id}
      data-object-kind="conic"
      transform={`translate(${x} ${y}) rotate(${angle})`}
      className={selected ? "geometry-object--selected" : undefined}
      onPointerDown={onPointerDown}
    >
      <Shape {...shapeProps} className="geometry-hit-target" fill="none" stroke="transparent" strokeWidth={16} />
      <Shape
        {...shapeProps}
        className="geometry-function"
        fill="none"
        style={{ stroke: object.style?.color }}
        strokeWidth={width}
        {...dashAttrs(object.style?.strokeDash)}
      />
    </g>
  );
}

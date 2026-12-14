export type Solid =
  | { kind: "sphere"; radius: number }
  | { kind: "cylinder" | "cone"; radius: number; height: number }
  | { kind: "prism"; width: number; depth: number; height: number };

function positive(n: unknown): number {
  if (typeof n !== "number" || !Number.isFinite(n) || n <= 0) throw new Error("invalid_solid");
  return n;
}

export function measureSolid(value: unknown): { area: number; volume: number } {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("invalid_solid");
  const solid = value as Record<string, unknown>;
  const size = Object.keys(solid).length;
  let area: number;
  let volume: number;
  if (solid.kind === "sphere" && size === 2) {
    const r = positive(solid.radius);
    area = 4 * Math.PI * r * r;
    volume = area * r / 3;
  } else if ((solid.kind === "cylinder" || solid.kind === "cone") && size === 3) {
    const r = positive(solid.radius);
    const h = positive(solid.height);
    const base = Math.PI * r * r;
    if (solid.kind === "cone") {
      area = base + Math.PI * r * Math.hypot(r, h);
      volume = base * h / 3;
    } else {
      area = 2 * Math.PI * r * (r + h);
      volume = base * h;
    }
  } else if (solid.kind === "prism" && size === 4) {
    const w = positive(solid.width);
    const d = positive(solid.depth);
    const h = positive(solid.height);
    area = 2 * (w * d + w * h + d * h);
    volume = w * d * h;
  } else {
    throw new Error("invalid_solid");
  }
  return { area: positive(area), volume: positive(volume) };
}

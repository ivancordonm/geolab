import { compileBivariate, sampleCount, type BivariateDefinition } from "./bivariate";

export interface SurfaceData {
  positions: Float32Array;
  indices: Uint32Array;
  colors: Float32Array;
  minZ: number;
  maxZ: number;
}

// A simple pole between samples reverses sign, with the midpoint more
// extreme than the endpoint on its side. A sign change alone is not a gap.
function crossesPole(a: number, mid: number, b: number, before?: number, after?: number): boolean {
  if ((a < 0 && b > 0) || (a > 0 && b < 0)) {
    // A second nearby zero crossing instead suggests a smooth local extremum.
    if (before !== undefined && Math.sign(before) === Math.sign(b)) return false;
    if (after !== undefined && Math.sign(after) === Math.sign(a)) return false;
    return mid < Math.min(a, b) * 1.8 || mid > Math.max(a, b) * 1.8;
  }
  return false;
}

function coordinate([lo, hi]: readonly [number, number], t: number): number {
  return t === 1 ? hi : lo + (hi - lo) * t;
}

function height(z: number, min: number, max: number): number {
  if (min === max) return 0.5;
  // The endpoints can each be finite while their difference overflows.
  return Number.isFinite(max - min)
    ? (z - min) / (max - min)
    : (z / 2 - min / 2) / (max / 2 - min / 2);
}

const blue = [0.025, 0.09, 0.55];
const teal = [0.01, 0.59, 0.52];
const gold = [1, 0.62, 0.08];

export function sampleSurface(definition: BivariateDefinition, resolution: number): SurfaceData {
  if (!Number.isInteger(resolution) || resolution < 3 || resolution > 128) {
    throw new Error("invalid_resolution");
  }
  // Sample the half-step grid once so adjacent cells share edge probes.
  const n = 2 * resolution - 1;
  const samples = new Float64Array(sampleCount(n, n));
  const evaluate = compileBivariate(definition);
  for (let j = 0; j < n; j++) {
    const y = coordinate(definition.domain.y, j / (n - 1));
    for (let i = 0; i < n; i++) {
      const x = coordinate(definition.domain.x, i / (n - 1));
      samples[j * n + i] = evaluate(x, y) ?? NaN;
    }
  }

  const triangles: number[] = [];
  for (let j = 0; j < resolution - 1; j++) {
    for (let i = 0; i < resolution - 1; i++) {
      const k = 2 * (j * n + i);
      const a = samples[k], b = samples[k + 2];
      const c = samples[k + 2 * n], d = samples[k + 2 * n + 2];
      const ab = samples[k + 1], ac = samples[k + n];
      const bd = samples[k + n + 2], cd = samples[k + 2 * n + 1];
      if (![a, b, c, d, ab, ac, bd, cd, samples[k + n + 1]].every(Number.isFinite)) continue;
      const left = i > 0;
      const right = i < resolution - 2;
      if (
        crossesPole(a, ab, b, left ? samples[k - 1] : undefined, right ? samples[k + 3] : undefined) ||
        crossesPole(c, cd, d, left ? samples[k + 2 * n - 1] : undefined, right ? samples[k + 2 * n + 3] : undefined) ||
        crossesPole(a, ac, c, samples[k - n], samples[k + 3 * n]) ||
        crossesPole(b, bd, d, samples[k - n + 2], samples[k + 3 * n + 2])
      ) continue;
      const v = j * resolution + i;
      const next = v + resolution;
      triangles.push(v, v + 1, next, next, v + 1, next + 1);
    }
  }
  if (!triangles.length) throw new Error("empty_surface");

  // Only referenced vertices contribute to the visible height range.
  const indices = new Uint32Array(triangles);
  const positions = new Float32Array(resolution * resolution * 3);
  const colors = new Float32Array(positions.length);
  const zAt = (v: number) => samples[2 * (Math.floor(v / resolution) * n + v % resolution)];
  let minZ = Infinity;
  let maxZ = -Infinity;
  for (const v of indices) {
    minZ = Math.min(minZ, zAt(v));
    maxZ = Math.max(maxZ, zAt(v));
  }
  for (let v = 0; v < resolution * resolution; v++) {
    const z = zAt(v);
    if (!Number.isFinite(z) || z < minZ || z > maxZ) continue;
    const t = height(z, minZ, maxZ);
    positions[3 * v] = 2 * (v % resolution) / (resolution - 1) - 1;
    positions[3 * v + 1] = 2 * t - 1;
    positions[3 * v + 2] = 1 - 2 * Math.floor(v / resolution) / (resolution - 1);
    const low = t < 0.5 ? blue : teal;
    const high = t < 0.5 ? teal : gold;
    const mix = t < 0.5 ? 2 * t : 2 * t - 1;
    for (let channel = 0; channel < 3; channel++) {
      colors[3 * v + channel] = low[channel] + mix * (high[channel] - low[channel]);
    }
  }
  return { positions, indices, colors, minZ, maxZ };
}

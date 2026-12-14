import { compileBivariate, sampleCount, type BivariateDefinition } from "./bivariate";

export interface ContourData {
  dx: number;
  dy: number;
  // Consecutive groups of four are independent (x1, y1, x2, y2) segments.
  curves: { level: number; segments: number[] }[];
}

interface Sample {
  x: number;
  y: number;
  z: number;
}

function parseLevels(text: string): number[] {
  const tokens = text.split(",", 11).map(token => token.trim());
  const levels = tokens.map(Number);
  if (tokens.length > 10 || new Set(levels).size !== levels.length ||
      tokens.some(token => !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(token)) ||
      !levels.every(Number.isFinite)) throw new Error("invalid_levels");
  return levels;
}

export function sampleContours(definition: BivariateDefinition, resolution: number, levels: string): ContourData {
  if (!Number.isInteger(resolution) || resolution < 3 || resolution > 128) {
    throw new Error("invalid_resolution");
  }
  const curves = parseLevels(levels).map(level => ({ level, segments: [] as number[] }));
  const evaluate = compileBivariate(definition);
  const [xmin, xmax] = definition.domain.x;
  const [ymin, ymax] = definition.domain.y;
  const dx = (xmax - xmin) / (resolution - 1);
  const dy = (ymax - ymin) / (resolution - 1);
  const n = 2 * resolution - 1;
  const grid = new Array<Sample>(sampleCount(n, n));
  for (let j = 0; j < n; j++) {
    const y = j === n - 1 ? ymax : ymin + dy * (j / 2);
    for (let i = 0; i < n; i++) {
      const x = i === n - 1 ? xmax : xmin + dx * (i / 2);
      grid[j * n + i] = { x, y, z: evaluate(x, y) ?? NaN };
    }
  }

  // A sign change can also indicate a pole. Require convergence in value,
  // not just shrinking coordinates. Always bisect from low to high z.
  function crossing(a: Sample, b: Sample, level: number): Sample | undefined {
    let lo = a.z < b.z ? a : b;
    let hi = a.z < b.z ? b : a;
    if (!(lo.z < level && level < hi.z)) return;
    // Estimate the local scale without letting a single extreme endpoint
    // (e.g. next to a pole) dominate. Near-grid roots need roundoff room.
    let tolerance = 0;
    for (let k = 0; k < 48; k++) {
      const x = lo.x + (hi.x - lo.x) / 2;
      const y = lo.y + (hi.y - lo.y) / 2;
      const z = evaluate(x, y);
      if (z === null) return;
      if (k === 0) {
        const near = Math.min(Math.abs(lo.z - level), Math.abs(hi.z - level));
        const far = Math.max(Math.abs(lo.z - level), Math.abs(hi.z - level));
        tolerance = 1e-10 * Math.max(near, Math.min(far, Math.abs(z - level)));
      }
      if (Math.abs(z - level) <= tolerance) return { x, y, z };
      if (z < level) lo = { x, y, z };
      else hi = { x, y, z };
    }
  }

  for (const { level, segments } of curves) {
    const exactEdges = new Set<number>();
    function triangle(i: number, j: number, k: number, c: Sample) {
      const a = grid[i], b = grid[j];
      const min = Math.min(a.z, b.z, c.z), max = Math.max(a.z, b.z, c.z);
      if (level < min || level > max || min === max) return;

      const hits: Sample[] = [];
      for (const [p, q] of [[a, b], [b, c], [c, a]]) {
        if (p.z === level) hits.push(p);
        else {
          const point = crossing(p, q, level);
          if (point) hits.push(point);
        }
      }
      if (hits.length !== 2) return;
      const [p, q] = hits;
      if (p.x === q.x && p.y === q.y) return;
      const mid = evaluate(p.x + (q.x - p.x) / 2, p.y + (q.y - p.y) / 2);
      if (mid === null || mid < min || mid > max) return;
      // Grid-aligned contours are shared by both incident triangles.
      if (min === level || max === level) {
        const u = a.z === level ? i : j;
        const v = c.z === level ? k : j;
        const key = Math.min(u, v) * grid.length + Math.max(u, v);
        if (exactEdges.has(key)) return;
        exactEdges.add(key);
      }
      segments.push(p.x, p.y, q.x, q.y);
    }

    // Split around the measured center instead of choosing a fixed diagonal
    // in saddle cells. Skip a whole cell if a half-step probe is undefined.
    for (let j = 0; j < n - 2; j += 2) {
      for (let i = 0; i < n - 2; i += 2) {
        const a = j * n + i, b = a + 2, c = b + 2 * n, d = a + 2 * n;
        const center = a + n + 1;
        if (![a, b, c, d, center, a + 1, b + n, d + 1, a + n].every(index => Number.isFinite(grid[index].z))) continue;
        let pivot = grid[center];
        // Alternating signs: the geometric center can be on the wrong
        // branch. Probe the stationary point of the bilinear interpolant.
        const za = grid[a].z, zb = grid[b].z, zc = grid[c].z, zd = grid[d].z;
        if ((Math.min(za, zc) > level && Math.max(zb, zd) < level) ||
            (Math.max(za, zc) < level && Math.min(zb, zd) > level)) {
          const cross = (za - zb) + (zc - zd);
          if (!Number.isFinite(cross)) continue;
          const x = grid[a].x + (grid[b].x - grid[a].x) * ((za - zd) / cross);
          const y = grid[a].y + (grid[d].y - grid[a].y) * ((za - zb) / cross);
          const z = evaluate(x, y);
          if (z === null) continue;
          pivot = { x, y, z };
        }
        triangle(a, b, center, pivot);
        triangle(b, c, center, pivot);
        triangle(c, d, center, pivot);
        triangle(d, a, center, pivot);
      }
    }
  }
  return { dx, dy, curves };
}

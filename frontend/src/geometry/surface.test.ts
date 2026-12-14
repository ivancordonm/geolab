import { describe, expect, it } from "vitest";
import type { BivariateDefinition } from "./bivariate";
import { sampleSurface } from "./surface";

function definition(expression: string): BivariateDefinition {
  return { version: 1, expression, domain: { x: [-1, 1], y: [-1, 1] }, parameters: {} };
}

describe("sampleSurface", () => {
  it("normalizes the closed domain and elevation with Three's Y axis up", () => {
    const data = sampleSurface({ ...definition("x+y"), domain: { x: [2, 4], y: [-4, 0] } }, 3);
    expect([data.minZ, data.maxZ]).toEqual([-2, 4]);
    expect(data.indices).toHaveLength(24);
    expect([...data.positions.slice(0, 3)]).toEqual([-1, -1, 1]);
    expect([...data.positions.slice(-3)]).toEqual([1, 1, -1]);
    expect(data.colors).toHaveLength(data.positions.length);
    expect(data.colors.every(c => c >= 0 && c <= 1)).toBe(true);
    expect(data.colors[0]).toBeLessThan(data.colors[data.colors.length - 3]);
  });

  it("centers flat functions even at maximum resolution", () => {
    const { indices, positions } = sampleSurface(definition("7"), 128);
    expect(indices).toHaveLength(127 * 127 * 6);
    expect(positions.every((p, i) => i % 3 !== 1 || p === 0)).toBe(true);
  });

  it.each([2, 129, 5.5, Infinity, NaN])("rejects resolution %s", resolution => {
    expect(() => sampleSurface(definition("x"), resolution)).toThrow("invalid_resolution");
  });

  it.each([[9, 0], [8, 0], [8, 0.06]])("does not bridge poles at resolution %i, x=%s", (resolution, pole) => {
    const data = sampleSurface(definition(`1/(x-${pole})`), resolution);
    for (let i = 0; i < data.indices.length; i += 3) {
      const xs = Array.from(data.indices.slice(i, i + 3), index => data.positions[3 * index]);
      expect(Math.min(...xs) > pole || Math.max(...xs) < pole).toBe(true);
    }
    expect(data.positions.every(Number.isFinite)).toBe(true);
  });

  it("retains smooth extrema and zero crossings", () => {
    expect(sampleSurface(definition("x^2+y^2-0.01"), 8).indices).toHaveLength(7 * 7 * 6);
    expect(sampleSurface(definition("(x-0.05)^2-0.01"), 8).indices).toHaveLength(7 * 7 * 6);
  });

  it("reports an empty result and rejects invalid expressions", () => {
    expect(() => sampleSurface(definition("sqrt(-1)"), 9)).toThrow("empty_surface");
    expect(() => sampleSurface(definition("z"), 9)).toThrow("invalid_expression");
  });

  it("keeps coordinates finite even if the height span overflows", () => {
    const mesh = sampleSurface(definition("x*10^308"), 3);
    expect(mesh.positions.every(v => Number.isFinite(v) && Math.abs(v) <= 1)).toBe(true);
  });
});

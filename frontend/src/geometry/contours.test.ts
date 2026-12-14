import { describe, expect, it } from "vitest";
import type { BivariateDefinition } from "./bivariate";
import { sampleContours } from "./contours";

function definition(expression: string): BivariateDefinition {
  return { version: 1, expression, domain: { x: [-1, 1], y: [-1, 1] }, parameters: {} };
}

describe("sampleContours", () => {
  it("uses physical coordinates, includes boundary lines and deduplicates exact edges", () => {
    const domain = { x: [2, 4], y: [-4, 0] } as const;
    const { dx, dy, curves } = sampleContours({ ...definition("x"), domain }, 5, " 3, 4, 2.25 ");
    expect([dx, dy]).toEqual([0.5, 1]);
    expect(curves.map(c => c.level)).toEqual([3, 4, 2.25]);
    for (const { level, segments } of curves) {
      let length = 0;
      for (let i = 0; i < segments.length; i += 4) {
        expect(segments[i]).toBeCloseTo(level, 8);
        expect(segments[i + 2]).toBeCloseTo(level, 8);
        const delta = Math.abs(segments[i + 3] - segments[i + 1]);
        expect(delta).toBeGreaterThan(0);
        length += delta;
      }
      expect(length).toBeCloseTo(4, 8);
    }
  });

  it.each([["x", "0.1"], ["x-0.1", "0"]])("retains near-grid lines for %s", (expression, levels) => {
    const s = sampleContours(definition(expression), 21, levels).curves[0].segments;
    let length = 0;
    for (let i = 0; i < s.length; i += 4) {
      expect(s[i]).toBeCloseTo(0.1, 8);
      length += Math.abs(s[i + 3] - s[i + 1]);
    }
    expect(length).toBeCloseTo(2, 8);
  });

  it("resolves the seven zero lines of the default surface", () => {
    const domain = { x: [-5, 5], y: [-5, 5] } as const;
    const s = sampleContours({ ...definition("sin(x)*cos(y)"), domain }, 65, "0").curves[0].segments;
    let length = 0;
    for (let i = 0; i < s.length; i += 4) {
      length += Math.hypot(s[i + 2] - s[i], s[i + 3] - s[i + 1]);
    }
    expect(length).toBeCloseTo(70, 1);
  });

  it("approximates a circle with accurate endpoints and bounded chord error", () => {
    const { curves, dx } = sampleContours(definition("x^2+y^2"), 33, "0.5");
    const s = curves[0].segments;
    let length = 0;
    for (let i = 0; i < s.length; i += 4) {
      const [x, y, u, v] = s.slice(i, i + 4);
      expect(x*x + y*y).toBeCloseTo(0.5, 7);
      expect(u*u + v*v).toBeCloseTo(0.5, 7);
      expect(Math.abs(((x+u)**2 + (y+v)**2) / 4 - 0.5)).toBeLessThan(dx*dx);
      length += Math.hypot(u-x, v-y);
    }
    expect(length).toBeCloseTo(Math.PI * Math.SQRT2, 2);
  });

  it.each([8, 9])("keeps the branches of a saddle on their axes at resolution %i", n => {
    const s = sampleContours(definition("x*y"), n, "0").curves[0].segments;
    let length = 0;
    for (let i = 0; i < s.length; i += 4) {
      const [x, y, u, v] = s.slice(i, i + 4);
      expect(Math.abs((x+u)*(y+v))).toBeLessThan(1e-8);
      length += Math.hypot(u-x, v-y);
    }
    expect(length).toBeCloseTo(4, 7);
  });

  it("keeps branches of a shifted hyperbola separate inside a saddle cell", () => {
    const s = sampleContours(definition("(x-0.04)*(y-0.05)"), 9, "0.00001").curves[0].segments;
    expect(s.length).toBeGreaterThan(0);
    for (let i = 0; i < s.length; i += 4) {
      expect((s[i] - 0.04) * (s[i + 2] - 0.04)).toBeGreaterThan(0);
      expect((s[i + 1] - 0.05) * (s[i + 3] - 0.05)).toBeGreaterThan(0);
    }
  });

  it.each(["1/x", "1/(x-0.06)", "sqrt(-1)", "0", "x^2+y^2", "x+2"])(
    "does not invent zero curves for %s", expression => {
      expect(sampleContours(definition(expression), 9, "0").curves[0].segments).toEqual([]);
    },
  );

  it("retains real roots near poles without joining across them", () => {
    const s = sampleContours(definition("1/(x-0.06)"), 16, "2").curves[0].segments;
    expect(s.length).toBeGreaterThan(0);
    for (let i = 0; i < s.length; i += 2) expect(s[i]).toBeCloseTo(0.56, 7);
  });

  it.each(["", "1,", "1,,2", "0x10", "0,-0", "NaN", "Infinity", "0,1,2,3,4,5,6,7,8,9,10"])(
    "rejects invalid level list %s", levels => {
      expect(() => sampleContours(definition("x"), 9, levels)).toThrow("invalid_levels");
    },
  );

  it.each([2, 129, 5.5])("rejects resolution %s", n => {
    expect(() => sampleContours(definition("x"), n, "1")).toThrow("invalid_resolution");
  });
});

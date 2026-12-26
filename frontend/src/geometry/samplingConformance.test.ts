import { describe, expect, it } from "vitest";
import fixture from "../../../shared/fixtures/functions/sampling.json";
import type { BivariateDefinition } from "./bivariate";
import { sampleContours } from "./contours";
import { sampleSurface } from "./surface";

// The same cases run against the Python port in backend/tests/test_surfaces.py.
describe("sampling conformance", () => {
  it.each(fixture.contours)("contours of $definition.expression", ({ definition, resolution, curves }) => {
    const actual = sampleContours(
      definition as unknown as BivariateDefinition, resolution, curves.map(c => c.level).join(","),
    );
    actual.curves.forEach(({ segments: s }, index) => {
      let length = 0;
      for (let i = 0; i < s.length; i += 4) length += Math.hypot(s[i + 2] - s[i], s[i + 3] - s[i + 1]);
      expect(s.length / 4).toBe(curves[index]!.segments);
      expect(length).toBeCloseTo(curves[index]!.length, 6);
    });
  });

  it.each(fixture.surfaces)("surface of $definition.expression", ({ definition, resolution, cells, minZ, maxZ }) => {
    const actual = sampleSurface(definition as unknown as BivariateDefinition, resolution);
    expect(actual.indices.length / 6).toBe(cells);
    expect(actual.minZ).toBeCloseTo(minZ, 9);
    expect(actual.maxZ).toBeCloseTo(maxZ, 9);
  });
});

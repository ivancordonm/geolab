import { describe, expect, it } from "vitest";
import cases from "../../../shared/fixtures/solids/measurements.json";
import { measureSolid } from "./solid";

describe("solid measurements", () => {
  it.each(cases.valid)("measures $solid", ({ solid, area, volume }) => {
    const actual = measureSolid(solid);
    expect(actual.area).toBeCloseTo(area, 9);
    expect(actual.volume).toBeCloseTo(volume, 9);
  });

  for (const solid of cases.invalid) {
    it(`rejects ${JSON.stringify(solid)}`, () => {
      expect(() => measureSolid(solid)).toThrow("invalid_solid");
    });
  }

  it.each([NaN, Infinity])("rejects radius %s", radius => {
    expect(() => measureSolid({ kind: "sphere", radius })).toThrow("invalid_solid");
  });
});

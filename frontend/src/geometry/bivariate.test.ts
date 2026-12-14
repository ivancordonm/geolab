import { describe, expect, it } from "vitest";
import cases from "../../../shared/fixtures/functions/bivariate.json";
import { compileBivariate, sampleCount } from "./bivariate";

describe("bivariate v1", () => {
  for (const [expression, x, y, expected] of cases.values) {
    it(`${expression} at (${x},${y})`, () => {
      const actual = compileBivariate({ ...cases.base, expression })(Number(x), Number(y));
      if (expected === null) expect(actual).toBeNull();
      else {
        expect(actual).toBeTypeOf("number");
        const tolerance = 1e-9 * Math.max(1, Math.abs(Number(expected)));
        expect(Math.abs(Number(actual) - Number(expected))).toBeLessThanOrEqual(tolerance);
      }
    });
  }
  it.each(cases.invalidExpressions)("rejects %s", expression => {
    expect(() => compileBivariate({ ...cases.base, expression })).toThrow("invalid_expression");
  });
  it.each(cases.invalidDefinitions)("rejects invalid %j", patch => {
    expect(() => compileBivariate({ ...cases.base, ...patch })).toThrow("invalid_definition");
  });
  it.each([" ".repeat(512)+"x", "-".repeat(128)+"x"])("bounds complexity", expression => {
    expect(() => compileBivariate({ ...cases.base, expression })).toThrow("complexity_limit");
  });
});

it("snapshots the domain and parameters and rejects nonfinite inputs", () => {
  const definition = structuredClone(cases.base);
  const evaluate = compileBivariate(definition);
  definition.parameters.a = 10;
  definition.domain.x[1] = 0;
  expect(evaluate(1, 0)).toBe(2);
  expect(evaluate(NaN, 0)).toBeNull();
  expect(() => compileBivariate({ ...definition, parameters: { a: Infinity } })).toThrow("invalid_definition");
});

it("limits grid sizes before allocating samples", () => {
  expect(sampleCount(256, 256)).toBe(65536);
  for (const [nx, ny] of [[1, 2], [257, 256], [2, 1025], [2.5, 3], [NaN, 4]]) {
    expect(() => sampleCount(nx, ny)).toThrow("invalid_resolution");
  }
});

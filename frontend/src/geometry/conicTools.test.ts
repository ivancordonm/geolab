import { describe, expect, it } from "vitest";
import fixture from "../../../shared/fixtures/conics.json";
import { DocumentPersistenceError, documentToScript, importDocumentJson } from "../persistence/documentPersistence";
import { GeometryGraph } from "./engine";

function obj(id: string, kind: string, definition: object) {
  return { id, label: id, kind, visible: true, definition };
}
function point(id: string, x: number, y: number) {
  return obj(id, "point", { type: "free", x, y });
}
function graph(...objects: object[]) {
  return new GeometryGraph(importDocumentJson(JSON.stringify({ ...fixture.document, objects })));
}
function cuts() {
  return [1, 2].map(index => obj("I" + index, "point", { type: "intersection_conic", line: "L", conic: "E", index }));
}
const line = obj("L", "line", { type: "through_points", pointA: "X", pointB: "Y" });
const ellipse = obj("E", "conic", { type: "ellipse_foci", focusA: "A", focusB: "B", point: "P" });

describe("geometric conics", () => {
  it("recomputes through degenerate configurations and restores descendants", () => {
    const g = graph(point("A", -3, 0), point("B", 3, 0), point("P", 0, 4), ellipse,
      point("X", -1, 4), point("Y", 1, 4), line, ...cuts());
    expect(g.values.get("I1")).toMatchObject({ type: "point", x: 0, y: 4 });
    expect(g.values.get("I2")).toMatchObject({ code: "no_intersection" });
    g.moveFreePoint("P", 0, 2);
    expect(g.values.get("I1")).toMatchObject({ code: "no_intersection" });
    g.moveFreePoint("P", 0, 0);
    expect(g.values.get("E")).toMatchObject({ code: "degenerate_conic" });
    expect(g.values.get("I1")).toMatchObject({ code: "parent_undefined" });
    g.moveFreePoint("P", 0, 8);
    expect(g.values.get("I1")).toMatchObject({ x: expect.closeTo(-Math.sqrt(73 * .75)), y: 4 });
    expect(g.values.get("I2")).toMatchObject({ x: expect.closeTo(Math.sqrt(73 * .75)), y: 4 });
    expect(documentToScript(g.document)).toContain("E = Ellipse(A, B, P)");
    expect(documentToScript(g.document)).toContain("I2 = Intersection(L, E, 2)");
  });
  it("uses the longer ellipse axis and omits finite directrices for circles", () => {
    const make = (a: number) => graph(obj("E", "conic", { type: "ellipse", x: 0, y: 1, a, b: 5, degrees: 0 }),
      obj("F", "point", { type: "conic_focus", conic: "E", index: 1 }),
      obj("D", "line", { type: "conic_directrix", conic: "E", index: 2 }));
    expect(make(4).values.get("F")).toMatchObject({ x: 0, y: -2 });
    expect(make(4).values.get("D")).toMatchObject({ a: 0, b: 1, c: -1 - 25/3 });
    expect(make(5).values.get("D")).toMatchObject({ code: "undefined_conic_element" });
  });
  it("handles intersections parallel to a parabola axis", () => {
    const g = graph(obj("E", "conic", { type: "parabola", x: 0, y: 0, p: 1, degrees: 0 }),
      point("X", 0, 4), point("Y", 1, 4), line, ...cuts());
    expect(g.values.get("I1")).toMatchObject({ x: 4, y: 4 });
    expect(g.values.get("I2")).toMatchObject({ code: "no_intersection" });
  });
  it("returns only one intersection at a rotated parabola vertex", () => {
    const g = graph(obj("E", "conic", { type: "parabola", x: 1, y: 2, p: 1, degrees: 45 }),
      point("X", 1, 2), point("Y", 0, 3), line, ...cuts());
    expect(g.values.get("I1")).toMatchObject({ x: 1, y: 2 });
    expect(g.values.get("I2")).toMatchObject({ code: "no_intersection" });
  });
  it("does not invent a point on an asymptote", () => {
    const g = graph(obj("E", "conic", { type: "hyperbola", x: 0, y: 0, a: 1, b: 1, degrees: 0 }),
      point("X", 0, 0), point("Y", 1, 1), line, ...cuts());
    expect(g.values.get("I1")).toMatchObject({ code: "no_intersection" });
    g.moveFreePoint("X", 0, 1);
    expect(g.values.get("I1")).toMatchObject({ x: expect.closeTo(-Math.SQRT2), y: 1 });
  });
  it("rejects malformed parent kinds and indices", () => {
    const E = obj("E", "conic", { type: "ellipse", x: 0, y: 0, a: 1, b: 1, degrees: 0 });
    expect(() => graph(E, obj("F", "point", { type: "conic_focus", conic: "E", index: 1, selector: "left" }))).toThrow(DocumentPersistenceError);
    expect(() => graph(E, obj("F", "point", { type: "conic_focus", conic: "E", index: 3 }))).toThrow(DocumentPersistenceError);
    expect(() => graph(point("E", 1, 0), obj("F", "point", { type: "conic_focus", conic: "E", index: 1 }))).toThrow(DocumentPersistenceError);
  });
});

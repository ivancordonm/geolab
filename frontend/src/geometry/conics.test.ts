import { describe, expect, it } from "vitest";

import fixture from "../../../shared/fixtures/conics.json";
import { documentToScript, exportDocumentJson, importDocumentJson } from "../persistence/documentPersistence";
import type { GeometryDocument } from "../types/geometry";
import { GeometryGraph, GeometryValidationError } from "./engine";

function documentWith(index: number, patch: Record<string, unknown>, kind = "conic"): GeometryDocument {
  const object = fixture.document.objects[index]!;
  return {
    ...fixture.document,
    objects: [{ ...object, kind, definition: { ...object.definition, ...patch } }],
  } as unknown as GeometryDocument;
}

describe("explicit conics", () => {
  it("preserves the original commands, including signed angles, through JSON", () => {
    const doc = importDocumentJson(JSON.stringify(fixture.document));
    expect(JSON.parse(exportDocumentJson(doc))).toEqual(fixture.document);
    expect(documentToScript(doc)).toBe(fixture.script);
  });

  it.each([
    [0, { a: 0 }],
    [1, { b: -1 }],
    [2, { p: 1e-10 }],
    [0, { a: 1e10 }],
    [1, { b: "1" }],
    [2, { p: true }],
    [0, { x: Infinity }],
    [1, { y: -1e10 }],
    [2, { degrees: undefined }],
    [0, { degrees: 1e10 }],
    [1, { degrees: NaN }],
    [0, { type: "free" }],
    [2, { a: 1 }],
  ] as const)("rejects invalid conic %i with %o", (index, patch) => {
    expect(() => new GeometryGraph(documentWith(index, patch))).toThrow(GeometryValidationError);
  });

  it("rejects conic definitions on other kinds", () => {
    expect(() => new GeometryGraph(documentWith(0, {}, "circle"))).toThrow(GeometryValidationError);
  });

  it("allows equal axes and inclusive bounds, normalizing full turns", () => {
    const doc = documentWith(0, { x: -1e9, y: 1e9, a: 1e-9, b: 1e-9, degrees: 720 });
    expect(new GeometryGraph(doc).values.get("e")).toMatchObject({ dx: 1, dy: 0 });
  });

  it("keeps cardinal directions exact after negative rotations", () => {
    const doc = documentWith(1, { degrees: -450 });
    expect(new GeometryGraph(doc).values.get("h")).toMatchObject({ dx: 0, dy: -1 });
  });
});

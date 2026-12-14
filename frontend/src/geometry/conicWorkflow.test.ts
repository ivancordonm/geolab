import { act, renderHook } from "@testing-library/react";
import { expect, it } from "vitest";

import basic from "../../../shared/fixtures/basic-geometry.json";
import { documentToScript, exportDocumentJson, importDocumentJson } from "../persistence/documentPersistence";
import { useConstructionTools } from "./useConstructionTools";
import { useGeometryState } from "./useGeometryState";

it("keeps toolbar intersections linked across save, movement, deletion and undo", () => {
  const initial = importDocumentJson(JSON.stringify(basic.document));
  const { result } = renderHook(() => {
    const geometry = useGeometryState(initial);
    const tools = useConstructionTools({
      document: geometry.document,
      onApplyObjectChanges: geometry.applyObjectChanges,
      onSelectObject: () => {},
    });
    return { geometry, tools };
  });
  const click = (id: string) => act(() => result.current.tools.handleObjectClick(id));
  act(() => result.current.tools.activateTool("ellipse"));
  click("A");
  click("B");
  click("C");
  const ellipse = result.current.geometry.document.objects.at(-1)!;
  expect(ellipse.kind).toBe("conic");
  act(() => result.current.tools.activateTool("intersection"));
  click(ellipse.id);
  click("l1");
  const saved = importDocumentJson(exportDocumentJson(result.current.geometry.document));
  expect(documentToScript(saved)).toContain("Ellipse(A, B, C)");
  const cuts = saved.objects.filter(o => o.definition.type === "intersection_conic");
  expect(cuts).toHaveLength(2);
  act(() => result.current.geometry.replaceDocument(saved));
  act(() => result.current.geometry.moveFreePoint("C", 2, Math.sqrt(21)));
  // Center (2,0), focal radius 2, semimajor axis 5.
  const values = cuts.map(o => result.current.geometry.values.get(o.id));
  expect(values).toEqual(expect.arrayContaining([
    { type: "point", x: expect.closeTo(-3), y: expect.closeTo(0) },
    { type: "point", x: expect.closeTo(7), y: expect.closeTo(0) },
  ]));
  act(() => result.current.geometry.removeObject(ellipse.id));
  for (const cut of cuts) expect(result.current.geometry.values.has(cut.id)).toBe(false);
  act(() => result.current.geometry.undo());
  expect(cuts.map(o => result.current.geometry.values.get(o.id))).toEqual(values);
});

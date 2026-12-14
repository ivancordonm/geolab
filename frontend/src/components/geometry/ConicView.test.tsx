import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import fixture from "../../../../shared/fixtures/conics.json";
import type { ConicValue, GeometryObject } from "../../types/geometry";
import { ConicView } from "./ConicView";

function draw(id: keyof typeof fixture.initialValues, onPointerDown = vi.fn()) {
  const object = fixture.document.objects.find((item) => item.id === id) as GeometryObject;
  const { container } = render(
    <svg>
      <ConicView
        object={object}
        value={fixture.initialValues[id] as ConicValue}
        viewport={{ centerX: 0, centerY: 0, scale: 20 }}
        size={{ width: 400, height: 300 }}
        selected={false}
        onPointerDown={onPointerDown}
      />
    </svg>,
  );
  return container;
}

describe("ConicView", () => {
  it.each(["e", "h", "p"] as const)("selects %s through a wider stroke without capturing the interior", (id) => {
    const onPointerDown = vi.fn();
    const view = draw(id, onPointerDown);
    const target = view.querySelector(".geometry-hit-target")!;
    expect(target).toHaveAttribute("fill", "none");
    expect(target).toHaveAttribute("stroke-width", "16");
    fireEvent.pointerDown(target);
    expect(onPointerDown).toHaveBeenCalledOnce();
  });

  it("maps the ellipse center and semiaxes to pixels and reverses the angle for SVG", () => {
    const view = draw("e");
    expect(view.querySelector("g")?.getAttribute("transform")).toMatch(/translate\(220[, ]+190\)\s*rotate\(-90\)/);
    const ellipse = view.querySelector("ellipse");
    expect(ellipse?.getAttribute("rx")).toBe("60");
    expect(ellipse?.getAttribute("ry")).toBe("40");
  });

  it("keeps the two hyperbola branches disconnected", () => {
    const view = draw("h");
    const path = view.querySelector("path")?.getAttribute("d");
    expect(path?.match(/M/g)).toHaveLength(2);
    expect(path).not.toMatch(/NaN|Infinity|Z/i);
  });

  it("draws the parabola as a quadratic curve at the transformed vertex", () => {
    const view = draw("p");
    expect(view.querySelector("g")?.getAttribute("transform")).toMatch(/translate\(240[, ]+90\)/);
    const path = view.querySelector("path")?.getAttribute("d");
    expect(path).toContain("Q");
    expect(path).not.toMatch(/NaN|Infinity|Z/i);
  });
});

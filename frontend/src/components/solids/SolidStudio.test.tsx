import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SolidStudio from "./SolidStudio";

vi.mock("@react-three/fiber", () => ({ Canvas: () => null }));
vi.mock("@react-three/drei", () => ({ OrbitControls: () => null }));
afterEach(() => {
  localStorage.removeItem("geolab.solid.v1");
  vi.restoreAllMocks();
});

function change(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

it("updates both measures and restores the last valid prism after a bad edit", () => {
  const view = render(<SolidStudio onExit={vi.fn()} />);
  change("Solid", "prism");
  change("Width (w)", "3");
  change("Depth (d)", "4");
  change("Height (h)", "5");
  expect(screen.getByText("94 u²")).toBeInTheDocument();
  expect(screen.getByText("60 u³")).toBeInTheDocument();
  change("Height (h)", "");
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(screen.getByText("60 u³")).toBeInTheDocument();
  view.unmount();
  render(<SolidStudio onExit={vi.fn()} />);
  expect(screen.getByLabelText("Height (h)")).toHaveValue(5);
  expect(screen.getByText("60 u³")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("recovers from invalid storage, changes formulas and exits", () => {
  localStorage.setItem("geolab.solid.v1", '{"kind":"sphere","radius":-1}');
  const exit = vi.fn();
  render(<SolidStudio onExit={exit} />);
  expect(screen.getByText("4πr²")).toBeInTheDocument();
  change("Radius (r)", "-1");
  expect(screen.getByRole("alert")).toBeInTheDocument();
  change("Radius (r)", "1.5");
  expect(screen.queryByRole("alert")).toBeNull();
  change("Solid", "cylinder");
  expect(screen.getByText("πr²h")).toBeInTheDocument();
  change("Solid", "cone");
  expect(screen.getByText("πr²h / 3")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to 2D" }));
  expect(exit).toHaveBeenCalledOnce();
});

import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SurfaceStudio from "./SurfaceStudio";

const reset = vi.fn();
vi.mock("@react-three/fiber", () => ({
  Canvas: ({ children }: React.PropsWithChildren) => <div>{children}</div>,
}));
vi.mock("@react-three/drei", () => ({
  OrbitControls: ({ ref }: { ref: React.RefObject<unknown> }) => {
    ref.current = { reset };
    return null;
  },
}));
vi.mock("./SurfaceMesh", () => ({
  SurfaceMesh: () => <div data-testid="mesh" />,
}));

class TestWorker {
  static current: TestWorker;
  constructor() { TestWorker.current = this; }
  postMessage = vi.fn();
  terminate = vi.fn();
  onmessage!: (event: { data: unknown }) => void;
  reply(data: unknown) { act(() => this.onmessage({ data })); }
}
afterEach(() => vi.unstubAllGlobals());

it("plots edits, keeps the previous mesh on errors and releases the worker", () => {
  vi.stubGlobal("Worker", TestWorker);
  const exit = vi.fn();
  render(<SurfaceStudio onExit={exit} />);
  const first = TestWorker.current;
  first.reply({ surface: { minZ: -1, maxZ: 1 } });
  expect(screen.getByTestId("mesh")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reset view" }));
  expect(reset).toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("z ="), { target: { value: "x*y" } });
  fireEvent.change(screen.getByLabelText("x min"), { target: { value: "-7" } });
  fireEvent.click(screen.getByRole("button", { name: "Plot" }));
  expect(first.terminate).toHaveBeenCalled();
  const next = TestWorker.current;
  expect(next.postMessage).toHaveBeenCalledWith(expect.objectContaining({
    definition: expect.objectContaining({ expression: "x*y", domain: { x: [-7, 5], y: [-5, 5] } }),
  }));
  next.reply({ error: "empty_surface" });
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(screen.getByTestId("mesh")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to 2D" }));
  expect(exit).toHaveBeenCalled();
});

it("switches to labeled contours and recalculates edits without WebGL", () => {
  vi.stubGlobal("Worker", TestWorker);
  render(<SurfaceStudio onExit={vi.fn()} />);
  const first = TestWorker.current;
  fireEvent.click(screen.getByRole("button", { name: "Contours" }));
  expect(first.terminate).toHaveBeenCalled();
  const result = { dx: 0.25, dy: 0.5, curves: [{ level: 0, segments: [-5, 0, 5, 0] }] };
  TestWorker.current.reply({ contours: result });
  expect(screen.getByRole("img", { name: "Contours" }).querySelector("path")).toBeTruthy();
  expect(screen.getByText("c = 0")).toBeInTheDocument();
  expect(screen.getByText(/Δx = 0.25.*Δy = 0.5/)).toBeInTheDocument();
  expect(screen.queryByTestId("mesh")).toBeNull();

  fireEvent.change(screen.getByLabelText("z ="), { target: { value: "x^2+y^2" } });
  fireEvent.change(screen.getByLabelText("y max"), { target: { value: "3" } });
  fireEvent.change(screen.getByLabelText(/Levels/), { target: { value: "-1" } });
  expect(TestWorker.current.postMessage).toHaveBeenCalledWith(expect.objectContaining({
    levels: "-1", definition: expect.objectContaining({ expression: "x^2+y^2", domain: { x: [-5, 5], y: [-5, 3] } }),
  }));
  TestWorker.current.reply({ contours: { ...result, curves: [{ level: -1, segments: [] }] } });
  expect(screen.getByText(/No contours/)).toBeInTheDocument();
  expect(screen.queryByText("c = 0")).toBeNull();
  fireEvent.change(screen.getByLabelText(/Levels/), { target: { value: "1," } });
  TestWorker.current.reply({ error: "invalid_levels" });
  expect(screen.getByRole("alert")).toHaveTextContent(/10/);
  fireEvent.click(screen.getByRole("button", { name: "3D" }));
  expect(TestWorker.current.postMessage.mock.calls[0][0].levels).toBeUndefined();
  TestWorker.current.reply({ surface: { minZ: 0, maxZ: 50 } });
  expect(screen.getByTestId("mesh")).toBeInTheDocument();
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { App } from "./App";
import { i18n } from "./i18n";

vi.mock("./components/surfaces/SurfaceStudio", () => ({
  default: ({ onExit }: { onExit: () => void }) => (
    <button onClick={onExit}>Exit surfaces</button>
  ),
}));

it("isolates the surface studio and returns to the same 2D tool", async () => {
  const user = userEvent.setup();
  render(<App />);
  const trigger = screen.getByRole("button", { name: i18n.t("surface.title") });
  const select = screen.getByRole("button", { name: "Select" });
  expect(select).toHaveAttribute("aria-pressed", "true");
  await user.click(trigger);
  const close = await screen.findByRole("button", { name: "Exit surfaces" });
  expect(screen.getByRole("dialog")).toHaveFocus();
  expect(trigger.closest("[inert]")).not.toBeNull();
  await user.keyboard("o");
  await user.click(close);
  expect(trigger.closest("[inert]")).toBeNull();
  expect(trigger).toHaveFocus();
  expect(select).toHaveAttribute("aria-pressed", "true");

  await user.click(trigger);
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

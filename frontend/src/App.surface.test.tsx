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

vi.mock("./components/solids/SolidStudio", () => ({
  default: ({ onExit }: { onExit: () => void }) => (
    <button onClick={onExit}>Exit solids</button>
  ),
}));

it.each(["surface", "solid"] as const)("isolates the %s studio and returns to the same 2D tool", async (studio) => {
  const user = userEvent.setup();
  render(<App />);
  const trigger = screen.getByRole("button", { name: i18n.t(`${studio}.title`) });
  const select = screen.getByRole("button", { name: "Select" });
  expect(select).toHaveAttribute("aria-pressed", "true");
  await user.click(trigger);
  const close = await screen.findByRole("button", { name: `Exit ${studio}s` });
  expect(screen.getByRole("dialog", { name: i18n.t(`${studio}.title`) })).toHaveFocus();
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

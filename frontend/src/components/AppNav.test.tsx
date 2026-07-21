import { screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { renderWorkbench } from "../test/render";
import { AppNav } from "./AppNav";

it("keeps the approved navigation order and real route targets", () => {
  renderWorkbench(<AppNav />);

  expect(screen.getByRole("navigation", { name: "工作台导航" }).textContent).toBe(
    "今日雷达时间线素材池知识库来源与费用任务设置",
  );
  expect(screen.getByRole("link", { name: "时间线" })).toHaveAttribute("href", "/timeline");
  expect(screen.getByRole("link", { name: "任务" })).toHaveAttribute("href", "/operations");
  expect(screen.getByRole("link", { name: "来源与费用" })).toHaveAttribute("href", "/providers");
  expect(screen.getByRole("link", { name: "知识库" })).toHaveAttribute("href", "/knowledge");
});

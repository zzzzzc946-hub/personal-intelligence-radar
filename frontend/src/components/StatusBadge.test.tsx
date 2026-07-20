import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { StatusBadge } from "./StatusBadge";

it.each([
  ["pending", "等待中"],
  ["running", "运行中"],
  ["partially_succeeded", "部分完成"],
  ["succeeded", "成功"],
  ["failed", "失败"],
  ["unavailable", "不可用"],
])("renders %s with a textual label", (status, label) => {
  render(<StatusBadge status={status} />);
  expect(screen.getByText(label)).toHaveAttribute("data-status", status);
});

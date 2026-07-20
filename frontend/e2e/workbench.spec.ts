import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { ids, installApiFixture } from "./fixtures/api";

async function expectStableLayout(page: Page, mobile: boolean) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  const [sidebarBox, workspaceBox] = await Promise.all([
    page.locator(".app-sidebar").boundingBox(),
    page.locator(".workspace").boundingBox(),
  ]);
  expect(sidebarBox).not.toBeNull();
  expect(workspaceBox).not.toBeNull();
  if (!mobile) expect(sidebarBox!.x + sidebarBox!.width).toBeLessThanOrEqual(workspaceBox!.x);
}

test("runs the complete local workbench without external Provider requests", async ({ page }, testInfo) => {
  const externalRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).origin !== "http://127.0.0.1:5173") externalRequests.push(request.url());
  });
  const requests = await installApiFixture(page);
  await page.goto("/settings");

  const workspaceInput = page.getByLabel("Workspace ID");
  const profileInput = page.getByLabel("Profile Draft ID");
  await workspaceInput.fill(ids.workspace);
  await profileInput.fill(ids.profile);
  await page.getByLabel("Knowledge Source ID（可选）").fill(ids.source);
  await page.getByLabel("Platform Source ID（可选）").fill(ids.source);
  await workspaceInput.focus();
  await page.keyboard.press("Tab");
  await expect(profileInput).toBeFocused();
  await expect.poll(() => profileInput.evaluate((element) => getComputedStyle(element).outlineWidth)).toBe("3px");
  await page.getByRole("button", { name: "保存设置" }).focus();
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "测试连接" }).click();
  await expect(page.getByText("成功", { exact: true })).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");

  await page.getByRole("link", { name: "今日雷达" }).click();
  await expect(page.getByText("供应链出现新的结构性信号")).toBeVisible();
  await expect(page.getByText("行业例行更新")).toBeVisible();
  await page.getByLabel("最低分").selectOption("90");
  await expect(page.getByText("供应链出现新的结构性信号")).toBeVisible();
  await expect(page.getByText("行业例行更新")).toBeHidden();
  const radarRow = page.getByRole("button", { name: /供应链出现新的结构性信号/ });
  await radarRow.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "关闭详情" })).toBeFocused();
  await expect(page.getByRole("dialog")).toContainText("local-fixture");
  await expect(page.getByRole("dialog")).toContainText("published_at");
  await expect(page.getByRole("dialog")).toContainText("AI、供应链");
  await expect(page.getByRole("dialog")).not.toContainText("[object Object]");
  const dialogBox = await page.getByRole("dialog").boundingBox();
  const navigationBoxAtDetail = await page.locator(".app-sidebar").boundingBox();
  if (testInfo.project.name === "mobile-390") expect(dialogBox!.y + dialogBox!.height).toBeLessThanOrEqual(navigationBoxAtDetail!.y);
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("button", { name: "保存素材" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(`feedback://${ids.operation}`)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(radarRow).toBeFocused();

  await page.getByRole("link", { name: "素材池" }).click();
  await expect(page.getByText("供应链出现新的结构性信号")).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "知识" }).click();
  await expect(page.getByText("notes/radar.md")).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "运行" }).click();
  await expect(page.getByText("部分完成", { exact: true })).toBeVisible();
  await expect(page.getByText(/provider_partial_with_a_deliberately_long/)).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "Provider 与费用" }).click();
  await expect(page.getByRole("heading", { name: "Provider 状态" })).toBeVisible();
  await expect(page.getByText("2.00000000 USD")).toBeVisible();
  await expect(page.getByText("0.12500000 USD")).toBeVisible();
  await expect(page.getByText("0.50000000 USD")).toBeVisible();
  await expect(page.getByText("0.00125000 USD")).toBeVisible();
  await expect(page.getByText("fixture_provider_unavailable_with_a_deliberately_long_error_code")).toBeVisible();
  await page.getByRole("button", { name: "执行 dry-run" }).click();
  await expect(page.getByText(`platform-fetch://${ids.operation}`)).toBeVisible();

  const output = page.getByText(`platform-fetch://${ids.operation}`);
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  const [outputBox, navigationBox] = await Promise.all([
    output.boundingBox(),
    page.locator(".app-sidebar").boundingBox(),
  ]);
  expect(outputBox).not.toBeNull();
  expect(navigationBox).not.toBeNull();
  if (testInfo.project.name === "mobile-390") {
    expect(outputBox!.y + outputBox!.height).toBeLessThanOrEqual(navigationBox!.y);
  }

  const dryRunRequest = requests.find((request) => request.method === "POST" && request.path.includes("/platforms/sources/"));
  const feedbackRequest = requests.find((request) => request.method === "POST" && request.path.includes("/feedback"));
  expect(feedbackRequest?.body).toMatchObject({ action: "saved", workspace_id: ids.workspace, profile_draft_id: ids.profile });
  expect(dryRunRequest?.body).toMatchObject({ mode: "dry_run", workspace_id: ids.workspace });
  expect(JSON.stringify(requests)).not.toContain("live_permit");
  expect(requests.every((request) => request.path.startsWith("/api/v1/"))).toBe(true);
  expect(externalRequests).toEqual([]);
  const unknownApiStatus = await page.evaluate(async () => (await fetch("/api/v1/__fixture_guard__")).status);
  expect(unknownApiStatus).toBe(501);
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.screenshot({ path: testInfo.outputPath(`${testInfo.project.name}.png`) });
});

test("shows the unconfigured empty state without API traffic", async ({ page }) => {
  let apiRequests = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/")) apiRequests += 1;
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "尚未配置 Workspace" })).toBeVisible();
  expect(apiRequests).toBe(0);
});

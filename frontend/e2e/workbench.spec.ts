import { expect, test } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";

import { expectedRadarHeader, ids, installApiFixture } from "./fixtures/api";

async function expectStableLayout(page: Page, mobile: boolean) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  const viewport = await page.evaluate(() => ({ width: window.innerWidth, height: window.innerHeight }));
  const header = page.locator(".app-header");
  const navigation = page.getByRole("navigation", { name: "工作台导航" });
  const workspace = page.locator(".workspace");
  await expect(navigation).toBeVisible();
  await expect(workspace).toBeVisible();

  const [headerBox, navigationBox, workspaceBox] = await Promise.all([
    header.boundingBox(),
    navigation.boundingBox(),
    workspace.boundingBox(),
  ]);
  expect(headerBox).not.toBeNull();
  expect(navigationBox).not.toBeNull();
  expect(workspaceBox).not.toBeNull();
  expect(headerBox!.x).toBe(0);
  expect(Math.round(headerBox!.x + headerBox!.width)).toBe(viewport.width);
  expect(navigationBox!.x).toBeGreaterThanOrEqual(headerBox!.x);
  expect(Math.round(navigationBox!.x + navigationBox!.width)).toBeLessThanOrEqual(Math.round(headerBox!.x + headerBox!.width));
  expect(navigationBox!.y).toBeGreaterThanOrEqual(headerBox!.y);
  expect(Math.round(navigationBox!.y + navigationBox!.height)).toBeLessThanOrEqual(Math.round(headerBox!.y + headerBox!.height));
  expect(workspaceBox!.x).toBe(0);
  expect(Math.round(workspaceBox!.x + workspaceBox!.width)).toBe(viewport.width);
  expect(workspaceBox!.y).toBeGreaterThanOrEqual(Math.round(headerBox!.y + headerBox!.height));
  if (mobile) expect(workspaceBox!.y).toBeGreaterThanOrEqual(headerBox!.y + headerBox!.height);
}

async function seedRadarSettings(page: Page, overrides: Partial<{
  theme: "light" | "dark";
  radarDensity: "comfortable" | "compact";
  radarSort: "recommended" | "latest";
  radarMinScore: number;
}> = {}) {
  await page.addInitScript((settings) => {
    localStorage.setItem("pir.workbench.settings.v1", JSON.stringify(settings));
  }, {
    workspaceId: ids.workspace,
    profileDraftId: ids.profile,
    knowledgeSourceId: ids.source,
    platformSourceId: ids.source,
    theme: "light",
    radarDensity: "comfortable",
    radarSort: "recommended",
    radarMinScore: 0,
    ...overrides,
  });
}

async function expectNoHorizontalOverflow(page: Page) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth === document.documentElement.clientWidth)).toBe(true);
}

async function expectSetupLayout(page: Page) {
  await expectNoHorizontalOverflow(page);
  const [pageBox, progressBox, stageBox, actionsBox] = await Promise.all([
    page.locator(".setup-page").boundingBox(),
    page.locator(".setup-progress").boundingBox(),
    page.locator(".setup-stage").boundingBox(),
    page.locator(".setup-actions").boundingBox(),
  ]);
  for (const box of [pageBox, progressBox, stageBox, actionsBox]) expect(box).not.toBeNull();
  expect(pageBox!.x).toBeGreaterThanOrEqual(0);
  expect(Math.round(pageBox!.x + pageBox!.width)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  expect(Math.round(progressBox!.y + progressBox!.height)).toBeLessThanOrEqual(Math.round(stageBox!.y));
  expect(Math.round(stageBox!.y + stageBox!.height)).toBeLessThanOrEqual(Math.round(actionsBox!.y));
}

async function expectHorizontallyContained(locator: Locator, viewportWidth: number) {
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(Math.round(box!.x + box!.width)).toBeLessThanOrEqual(viewportWidth);
}

async function expectDrawerGeometry(page: Page, viewport: { width: number; height: number }) {
  const drawer = page.getByRole("dialog");
  const drawerBox = await drawer.boundingBox();
  const closeButtonBox = await drawer.getByRole("button", { name: "关闭详情" }).boundingBox();
  expect(drawerBox).not.toBeNull();
  expect(closeButtonBox).not.toBeNull();
  expect(Math.abs(closeButtonBox!.width - closeButtonBox!.height)).toBeLessThanOrEqual(1);
  if (viewport.width <= 390) {
    expect(drawerBox!.x).toBe(0);
    expect(drawerBox!.width).toBe(viewport.width);
    expect(Math.round(drawerBox!.y + drawerBox!.height)).toBe(viewport.height);
    for (const locator of [
      drawer.locator("#entity-drawer-title"),
      drawer.getByRole("button", { name: "关闭详情" }),
      drawer.getByRole("button", { name: "标记相关" }),
      drawer.getByRole("button", { name: "保存素材" }),
      drawer.getByRole("button", { name: "忽略" }),
    ]) await expectHorizontallyContained(locator, viewport.width);
    return;
  }

  expect(drawerBox!.x).toBeGreaterThan(0);
  expect(Math.round(drawerBox!.x + drawerBox!.width)).toBe(viewport.width);
  expect(drawerBox!.y).toBe(0);
  expect(Math.round(drawerBox!.y + drawerBox!.height)).toBe(viewport.height);
  const contentHeading = page.getByRole("heading", { name: "今日情报" });
  await expectHorizontallyContained(contentHeading, viewport.width);
  const contentHeadingBox = await contentHeading.boundingBox();
  expect(contentHeadingBox).not.toBeNull();
  expect(Math.round(contentHeadingBox!.x + contentHeadingBox!.width)).toBeLessThanOrEqual(Math.round(drawerBox!.x));
  await expectHorizontallyContained(drawer.locator("#entity-drawer-title"), viewport.width);
  await expectHorizontallyContained(drawer.getByRole("button", { name: "关闭详情" }), viewport.width);
  await expectHorizontallyContained(drawer.getByRole("button", { name: "保存素材" }), viewport.width);
}

test("opens filtered command-center intelligence in the complete analysis route", async ({ page }) => {
  await seedRadarSettings(page);
  await installApiFixture(page.context());
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "今日情报" })).toBeVisible();
  const header = expectedRadarHeader();
  await expect(page.locator(".radar-header-context > time")).toHaveText(header.localDate);
  await expect(page.getByRole("group", { name: "当前响应统计" })).toContainText(`今日新增${header.todayAdded}`);
  await expect(page.getByRole("group", { name: "当前响应统计" })).toContainText(`高相关${header.highRelevance}`);
  await expect(page.getByRole("group", { name: "当前响应统计" })).toContainText(`待跟踪${header.pendingTracking}`);
  await expect(page.getByText("本地服务", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "抓取免费来源" }).click();
  await expect(page.getByRole("region", { name: "免费来源抓取结果" })).toContainText("BBC World");
  await expect(page.getByRole("region", { name: "免费来源抓取结果" })).toContainText("TechCrunch");
  await expectNoHorizontalOverflow(page);
  await expect(page.locator(".app-shell")).toHaveAttribute("data-theme", "light");
  await expect(page.getByRole("complementary", { name: "实时脉冲" }).getByRole("listitem")).toHaveCount(8);
  const advancedToggle = page.getByRole("button", { name: "高级筛选" });
  await expect(advancedToggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByLabel("排序")).toBeHidden();
  await advancedToggle.click();
  await expect(advancedToggle).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByLabel("排序")).toBeVisible();
  for (const label of ["相关度", "热度", "新鲜度", "来源可信度", "来源平台"]) {
    await expect(page.getByLabel(label)).toBeDisabled();
  }
  const pulse = page.getByRole("complementary", { name: "实时脉冲" });
  await expect(pulse.getByRole("listitem").first()).toContainText("个来源");
  await expect(pulse.getByRole("link", { name: "查看完整时间线", exact: true })).toHaveAttribute("href", "/timeline");
  const pulseToggle = page.getByRole("button", { name: "收起实时脉冲" });
  await pulseToggle.click();
  await expect(page.getByRole("complementary", { name: "实时脉冲" }).getByRole("listitem")).toHaveCount(0);
  await page.getByRole("button", { name: "展开实时脉冲" }).click();
  await expect(page.getByRole("complementary", { name: "实时脉冲" }).getByRole("listitem")).toHaveCount(8);
  await page.getByRole("button", { name: "风险预警", exact: true }).click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await page.getByRole("article").first().getByRole("button").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("link", { name: "完整分析" }).click();
  await expect(page).toHaveURL(/\/intelligence\/content\//);
});

test("uses deterministic radar fixtures for sorting, feedback, source fallback, and partial detail", async ({ page }) => {
  await seedRadarSettings(page);
  await installApiFixture(page.context());
  await page.goto("/");

  await expect(page.locator(".radar-primary .radar-card strong")).toHaveText([
    "供应链出现新的结构性信号",
    "高优先级供应风险需要复核",
    "并列推荐的较晚信号",
    "并列推荐的较早信号",
    "缺少摘要但仍可追溯的线索",
    "这是一条用于验证窄屏断行与卡片布局不会水平溢出的超长情报标题其中包含多个连续的主题关键词和需要保持可读性的补充说明",
    "社区正在讨论新的创作工作流",
    "重点账号发布了新的系列主题",
    "部分详情不可用且来源地址无效",
    "行业例行更新",
  ]);

  for (const [label, count] of [["今日必看", 1], ["灵感素材", 6], ["账号机会", 1], ["事件跟踪", 1], ["风险预警", 1]] as const) {
    await page.getByRole("button", { name: label, exact: true }).click();
    await expect(page.getByRole("article")).toHaveCount(count);
  }

  await page.getByRole("button", { name: "全部", exact: true }).click();
  await page.locator(".radar-primary").getByRole("button", { name: /供应链出现新的结构性信号/ }).click();
  const drawer = page.getByRole("dialog");
  await expect(drawer.getByRole("link", { name: "打开主来源" })).toHaveAttribute("href", "https://example.test/reports/supply-chain?source=fixture");
  await expect(drawer.getByRole("link", { name: "打开主来源" })).toContainText("example.test");
  await page.getByRole("button", { name: "关闭详情" }).click();

  await page.locator(".radar-primary").getByRole("button", { name: /缺少摘要但仍可追溯的线索/ }).click();
  await expect(drawer.locator(".entity-drawer-summary")).toHaveCount(0);
  await page.getByRole("button", { name: "关闭详情" }).click();

  await page.locator(".radar-primary").getByRole("button", { name: /部分详情不可用且来源地址无效/ }).click();
  await expect(drawer).toContainText("部分详情暂不可用，已保留成功返回的数据。");
  await expect(drawer).toContainText("暂无可验证主来源");
  await page.getByRole("button", { name: "关闭详情" }).click();

  await page.getByRole("button", { name: "风险预警", exact: true }).click();
  await page.getByRole("article").getByRole("button").click();
  await expect(drawer.getByRole("heading", { name: "冲突" })).toBeVisible();
  await expect(drawer).toContainText("published_at");
  await expect(drawer).toContainText("2 个来源值");
  await page.getByRole("button", { name: "关闭详情" }).click();

  await page.getByRole("link", { name: "查看完整时间线", exact: true }).click();
  await expect(page.getByRole("article").filter({ hasText: "社区正在讨论新的创作工作流" })).toContainText("已保存");
});

test("keeps the drawer usable without overflow across sizes, dark compact density, and reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await seedRadarSettings(page, { theme: "dark", radarDensity: "compact" });
  await installApiFixture(page.context());
  await page.goto("/");

  await expect(page.locator(".app-shell")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator(".app-shell")).toHaveAttribute("data-density", "compact");
  await expect(page.getByRole("button", { name: /这是一条用于验证窄屏断行/ })).toBeVisible();
  await page.getByRole("button", { name: "风险预警", exact: true }).click();
  await page.getByRole("article").getByRole("button").click();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  expect(Number.parseFloat(await page.locator(".radar-card-open").first().evaluate((element) => getComputedStyle(element).transitionDuration))).toBeLessThanOrEqual(0.01);

  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 768 }, { width: 390, height: 844 }, { width: 320, height: 720 }]) {
    await page.setViewportSize(viewport);
    await expectNoHorizontalOverflow(page);
    await expectStableLayout(page, viewport.width <= 390);
    await expectDrawerGeometry(page, viewport);
  }
});

test("runs the complete local workbench without external Provider requests", async ({ page }, testInfo) => {
  const fixture = await installApiFixture(page.context(), { setup: "empty" });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "创建你的情报雷达" })).toBeVisible();
  await page.getByLabel("工作空间名称").fill("我的内容雷达");
  await page.getByLabel("关注领域（可选）").fill("内容科技");
  await page.getByRole("button", { name: "下一步：知识" }).click();
  await expect(page.getByRole("heading", { name: "连接你的知识" })).toBeVisible();
  await page.getByRole("button", { name: "下一步：免费来源" }).click();
  await page.getByRole("checkbox", { name: /BBC World/ }).check();
  await page.getByRole("button", { name: "下一步：确认" }).click();
  await expect(page.getByRole("heading", { name: "确认你的本地雷达" })).toBeVisible();
  await expectSetupLayout(page);
  await page.screenshot({ path: testInfo.outputPath(`onboarding-confirm-${testInfo.project.name}.png`) });
  await page.getByRole("button", { name: "创建并进入雷达" }).click();
  await expect(page.getByRole("heading", { name: "今日情报" })).toBeVisible();

  const storedSettings = await page.evaluate(() => JSON.parse(localStorage.getItem("pir.workbench.settings.v1") ?? "null"));
  expect(storedSettings).toMatchObject({
    workspaceId: ids.workspace,
    profileDraftId: ids.profile,
    knowledgeSourceId: ids.source,
  });
  const bootstrapRequest = fixture.requests.find((request) => request.path === "/api/v1/setup/bootstrap");
  expect(bootstrapRequest?.body).toMatchObject({
    workspace_name: "我的内容雷达",
    industry: "内容科技",
    knowledge_path: null,
    rss_catalog_keys: ["world"],
    custom_rss_urls: [],
  });
  const onboardingRequests = fixture.requests.map((request) => request.path);
  expect(onboardingRequests.some((path) => /tikhub|qveris/i.test(path))).toBe(false);

  await page.getByRole("link", { name: "设置" }).click();
  await page.getByText("高级信息").click();
  await expect(page.getByText(ids.workspace, { exact: true })).toBeVisible();
  await expect(page.getByText(ids.profile, { exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: /Workspace ID|Profile Draft ID/ })).toHaveCount(0);
  await page.getByRole("button", { name: "测试连接" }).click();
  await expect(page.getByText("成功", { exact: true })).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");

  await page.getByRole("link", { name: "今日雷达" }).click();
  const radarPrimary = page.locator(".radar-primary");
  await expect(radarPrimary.getByText("供应链出现新的结构性信号", { exact: true })).toBeVisible();
  await expect(radarPrimary.getByText("行业例行更新", { exact: true })).toBeVisible();
  await page.getByRole("slider", { name: "推荐强度" }).fill("90");
  await expect(radarPrimary.getByText("供应链出现新的结构性信号", { exact: true })).toBeVisible();
  await expect(radarPrimary.getByText("行业例行更新", { exact: true })).toBeHidden();
  const radarRow = radarPrimary.getByRole("button", { name: /供应链出现新的结构性信号/ });
  await radarRow.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "关闭详情" })).toBeFocused();
  await expect(page.locator(".app-header")).toHaveAttribute("inert", "");
  await expect(page.locator(".workspace")).toHaveAttribute("inert", "");
  expect(await page.getByRole("dialog").evaluate((element) => element.closest(".workspace") === null)).toBe(true);
  expect(await page.evaluate(() => document.elementFromPoint(2, 2)?.classList.contains("entity-modal-backdrop"))).toBe(true);
  await page.locator(".app-header").getByRole("link", { name: "时间线", exact: true }).evaluate((element) => (element as HTMLElement).focus());
  await expect(page.getByRole("button", { name: "关闭详情" })).toBeFocused();
  await expect(page.getByRole("dialog")).toContainText("local-fixture");
  await expect(page.getByRole("dialog")).toContainText("AI、供应链");
  await expect(page.getByRole("dialog")).not.toContainText("[object Object]");
  await expectNoHorizontalOverflow(page);
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("button", { name: "保存素材" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(`feedback://${ids.operation}`)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(radarRow).toBeFocused();
  await expect(page.locator(".app-header")).not.toHaveAttribute("inert", "");
  await expect(page.locator(".workspace")).not.toHaveAttribute("inert", "");

  await page.getByRole("link", { name: "素材池", exact: true }).click();
  await expect(page).toHaveURL(/\/materials$/);
  await expect(page.getByRole("heading", { name: "素材池" })).toBeVisible();
  await expect(page.locator(".material-row").filter({ hasText: "供应链出现新的结构性信号" })).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "知识库" }).click();
  await expect(page.getByText("notes/radar.md")).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "任务" }).click();
  await expect(page.getByText("部分完成", { exact: true })).toBeVisible();
  await expect(page.getByText(/provider_partial_with_a_deliberately_long/)).toBeVisible();
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.getByRole("link", { name: "来源与费用" }).click();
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
  await expect(output).toBeVisible();
  await expectNoHorizontalOverflow(page);

  const dryRunRequest = fixture.requests.find((request) => request.method === "POST" && request.path.includes("/platforms/sources/"));
  const feedbackRequest = fixture.requests.find((request) => request.method === "POST" && request.path.includes("/feedback"));
  expect(feedbackRequest?.body).toMatchObject({ action: "saved", workspace_id: ids.workspace, profile_draft_id: ids.profile });
  expect(dryRunRequest?.body).toMatchObject({ mode: "dry_run", workspace_id: ids.workspace });
  expect(JSON.stringify(fixture.requests)).not.toContain("live_permit");
  expect(fixture.requests.every((request) => request.path.startsWith("/api/v1/"))).toBe(true);
  const unknownApiStatus = await page.evaluate(async () => (await fetch("/api/v1/__fixture_guard__")).status);
  expect(unknownApiStatus).toBe(501);
  const activeOrigin = new URL(page.url());
  const escapedUrl = new URL("/provider-like-path", activeOrigin).toString();
  const sameOriginFetchRejected = await page.evaluate(async () => {
    try {
      await fetch("/provider-like-path");
      return false;
    } catch {
      return true;
    }
  });
  expect(sameOriginFetchRejected).toBe(true);
  activeOrigin.port = String(Number(activeOrigin.port) + 1);
  const blockedUrl = `${activeOrigin.origin}/provider-like-path`;
  const foreignFetchRejected = await page.evaluate(async (url) => {
    try {
      await fetch(url);
      return false;
    } catch {
      return true;
    }
  }, blockedUrl);
  expect(foreignFetchRejected).toBe(true);
  expect(fixture.frontendOrigin).toBe(new URL(page.url()).origin);
  expect(fixture.blockedRequests).toEqual([blockedUrl]);
  expect(fixture.escapedRequests).toEqual([escapedUrl]);
  await expectStableLayout(page, testInfo.project.name === "mobile-390");
  await page.screenshot({ path: testInfo.outputPath(`${testInfo.project.name}.png`) });
});

test("blocks canonical blank source navigation before the popup can reach the network", async ({ page, context }) => {
  await seedRadarSettings(page);
  const fixture = await installApiFixture(page.context());
  const failedRequests: string[] = [];
  context.on("requestfailed", (request) => failedRequests.push(request.url()));
  await page.goto("/");
  await page.locator(".radar-primary").getByRole("button", { name: /供应链出现新的结构性信号/ }).click();
  const sourceLink = page.getByRole("link", { name: "打开主来源" });
  const sourceUrl = "https://example.test/reports/supply-chain?source=fixture";

  const popupPromise = page.waitForEvent("popup");
  await sourceLink.click();
  const popup = await popupPromise;

  await expect.poll(() => fixture.blockedRequests).toEqual([sourceUrl]);
  await expect.poll(() => failedRequests).toContain(sourceUrl);
  expect(fixture.requests.every((request) => request.path.startsWith("/api/v1/"))).toBe(true);
  await popup.close();
});

test("shows first-run onboarding when setup discovery is empty", async ({ page }) => {
  const fixture = await installApiFixture(page.context(), { setup: "empty" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "创建你的情报雷达" })).toBeVisible();
  expect(fixture.requests.map((request) => request.path).sort()).toEqual([
    "/api/v1/setup/catalog",
    "/api/v1/setup/state",
  ]);
});

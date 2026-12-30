import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";

const caseId = "case-001";

const queuePayload = {
  success: true,
  data: {
    items: [
      {
        caseId,
        seedEntity: "entity-hub",
        traceEdgeCount: 2,
        totalFlowAmount: 125000,
        evidenceCount: 2,
        latestDisposition: "UNREVIEWED",
      },
    ],
    total: 1,
  },
};

const workbenchPayload = {
  success: true,
  data: {
    case: {
      caseId,
      seedEntity: "entity-hub",
      snapshotHash: "snapshot-001",
      createdAt: "2026-12-28T12:00:00Z",
      traceEdgeIds: ["edge-001", "edge-002"],
    },
    evidence: [
      {
        category: "Source alert",
        sourceReference: "alert-001",
        payloadSummary: "Synthetic suspicious flow for UI testing.",
      },
    ],
    pins: [],
    trace: {
      nodes: [
        { nodeId: "entity-hub", entityType: "account", isSeed: true, riskScore: 0.84 },
        { nodeId: "entity-leaf", entityType: "account", isSeed: false, riskScore: 0.42 },
      ],
      edges: [
        { edgeId: "edge-001", source: "entity-hub", target: "entity-leaf", flowAmount: 125000, relationshipType: "posted" },
      ],
      isTruncated: false,
    },
    hypothesis: {
      status: "AI_UNAVAILABLE",
      summary: "AI is unavailable for this pilot snapshot.",
      claims: [],
    },
  },
};

const discoveryPayload = {
  success: true,
  data: {
    cutoff: "2026-12-28T12:00:00Z",
    candidates: [{ kind: "hub", account_id: "entity-hub", entity_id: "entity-hub" }],
    transactions: [
      { id: "tx-001", source: "entity-hub", target: "entity-leaf", amountVnd: 125000, status: "posted" },
      { id: "tx-002", source: "entity-hub", target: "blocked", amountVnd: 50000, status: "blocked" },
    ],
  },
};

const feedbackPayload = { success: true, data: { items: [] } };

async function fulfill(route: Route, payload: unknown): Promise<void> {
  await route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(payload),
  });
}

async function mockApi(page: Page): Promise<void> {
  await page.route("**/cases**", async (route) => {
    const requestUrl = new URL(route.request().url());
    const pathname = requestUrl.pathname;

    if (pathname.endsWith("/workbench")) {
      await fulfill(route, workbenchPayload);
    } else if (pathname.endsWith("/discovery")) {
      await fulfill(route, discoveryPayload);
    } else if (pathname.endsWith("/feedback")) {
      await fulfill(route, feedbackPayload);
    } else if (pathname === "/cases") {
      await fulfill(route, queuePayload);
    } else {
      await route.continue();
    }
  });
}

async function connectAndOpenCase(page: Page): Promise<void> {
  await page.getByLabel("Analyst ID").fill("maker");
  await page.getByLabel("Bearer token").fill("pilot-token");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("heading", { name: "Assigned cases" })).toBeVisible();
  await page.getByRole("button", { name: new RegExp(caseId) }).click();
  await expect(page.getByRole("heading", { name: caseId })).toBeVisible();
}

test.describe("FCIP analyst workbench", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await page.goto("/");
  });

  test("completes the protected queue to evidence workbench journey", async ({ page }) => {
    await connectAndOpenCase(page);

    await expect(page.getByRole("heading", { name: "Evidence and findings" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Transaction graph" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Activity and approvals" })).toBeVisible();
    await expect(page.getByText("entity-hub", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("posted", { exact: true })).toBeVisible();
    await expect(page.getByText("blocked", { exact: true })).toBeVisible();
    await expect(page.locator("#graph-svg")).toBeVisible();
    await expect(page.getByRole("button", { name: "Live updates: Off" })).toBeVisible();
    const alerts = page.getByRole("button", { name: /Alerts/ });
    await alerts.click();
    await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
    await alerts.click();
    await page.getByRole("button", { name: "Live updates: Off" }).click();
    await expect(page.getByRole("button", { name: "Live updates: On" })).toHaveAttribute("aria-pressed", "true");
  });

  test("switches themes and keeps workflow state accessible", async ({ page }) => {
    await connectAndOpenCase(page);

    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.getByRole("button", { name: "Switch to light theme" })).toBeVisible();
    await expect.poll(() => page.locator("html").evaluate((element) => getComputedStyle(element).colorScheme)).toBe("dark");

    const assessLink = page.getByRole("link", { name: "Assess attribution" });
    await assessLink.click();
    await expect(assessLink).toHaveAttribute("aria-current", "step");
    await expect(page.getByRole("link", { name: "Explore evidence" })).not.toHaveAttribute("aria-current", "step");
  });

  test("keeps mobile queue controls and form semantics available", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole("button", { name: "Show case queue" })).toBeVisible();
    await expect(page.locator("#sidebar")).toBeVisible();
    await expect.poll(() => page.locator(".shell").evaluate((element) => getComputedStyle(element).display)).toBe("block");
    await expect(page.getByLabel("Analyst ID")).toHaveAttribute("autocomplete", "username");
    await expect(page.getByLabel("Bearer token")).toHaveAttribute("type", "password");
    expect(await page.locator('[aria-live="polite"]').count()).toBeGreaterThan(0);
  });

  test("has no serious or critical accessibility violations", async ({ page }) => {
    const results = await new AxeBuilder({ page }).analyze();
    expect(results.violations.filter((violation) => violation.impact === "serious" || violation.impact === "critical")).toEqual([]);
  });

  test("matches desktop and mobile shell visual baselines", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await expect(page).toHaveScreenshot("workbench-shell-desktop.png", { animations: "disabled", maxDiffPixelRatio: 0.02 });
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page).toHaveScreenshot("workbench-shell-mobile.png", { animations: "disabled", maxDiffPixelRatio: 0.02 });
  });
});

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";

const caseId = "case-001";

const queuePayload = {
  success: true,
  data: {
    items: [{ caseId, seedEntity: "entity-hub", traceEdgeCount: 1, totalFlowAmount: 125000, evidenceCount: 1, latestDisposition: "UNREVIEWED" }],
    total: 1,
  },
};

const workbenchPayload = {
  success: true,
  data: {
    case: { caseId, seedEntity: "entity-hub", snapshotHash: "snapshot-001", traceEdgeIds: ["edge-001"] },
    evidence: [{ category: "Source alert", sourceReference: "alert-001", payloadSummary: "Synthetic suspicious flow for UI testing." }],
    pins: [],
    trace: {
      nodes: [
        { nodeId: "entity-hub", entityType: "account", isSeed: true, riskScore: 0.84 },
        { nodeId: "entity-leaf", entityType: "account", isSeed: false, riskScore: 0.42 },
      ],
      edges: [{ edgeId: "edge-001", source: "entity-hub", target: "entity-leaf", flowAmount: 125000, relationshipType: "posted" }],
      isTruncated: false,
    },
    hypothesis: { status: "AI_UNAVAILABLE", summary: "AI is unavailable for this pilot snapshot.", claims: [] },
  },
};

const discoveryPayload = {
  success: true,
  data: {
    cutoff: "2026-12-28T12:00:00Z",
    candidates: [{ kind: "hub", account_id: "entity-hub", entity_id: "entity-hub" }],
    transactions: [{ id: "tx-001", source: "entity-hub", target: "entity-leaf", amountVnd: 125000, status: "posted" }],
  },
};

const feedbackPayload = { success: true, data: { items: [] } };

async function fulfill(route: Route, payload: unknown): Promise<void> {
  await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(payload) });
}

async function mockApi(page: Page): Promise<void> {
  await page.route("**/cases**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/workbench")) return fulfill(route, workbenchPayload);
    if (pathname.endsWith("/discovery")) return fulfill(route, discoveryPayload);
    if (pathname.endsWith("/feedback")) return fulfill(route, feedbackPayload);
    if (pathname === "/cases") return fulfill(route, queuePayload);
    return route.continue();
  });
}

async function connectAndOpenCase(page: Page): Promise<void> {
  await page.getByLabel("Analyst ID").fill("maker");
  await page.getByLabel("Bearer token").fill("pilot-token");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("heading", { name: "Case queue" })).toBeVisible();
  await page.getByRole("button", { name: new RegExp(caseId) }).click();
  await expect(page.getByRole("heading", { name: caseId })).toBeVisible();
}

test.describe("FCIP React analyst workbench", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await page.goto("/");
  });

  test("completes the React queue to workbench journey", async ({ page }) => {
    await connectAndOpenCase(page);
    await expect(page.getByRole("heading", { name: "Evidence and findings" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Transaction graph" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Discovered transactions" })).toBeVisible();
    await expect(page.getByText("entity-hub", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Live updates: Off" })).toBeVisible();
    await page.getByRole("button", { name: /^Alerts/ }).click();
    await expect(page.getByRole("button", { name: "Clear" })).toBeVisible();
  });

  test("keeps React theme, workflow, and accessibility semantics", async ({ page }) => {
    await connectAndOpenCase(page);
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    const assessLink = page.getByRole("link", { name: /Assess attribution/ });
    await assessLink.click();
    await expect(assessLink).toHaveAttribute("aria-current", "step");
    const results = await new AxeBuilder({ page }).analyze();
    expect(results.violations.filter((violation) => violation.impact === "serious" || violation.impact === "critical")).toEqual([]);
  });
});

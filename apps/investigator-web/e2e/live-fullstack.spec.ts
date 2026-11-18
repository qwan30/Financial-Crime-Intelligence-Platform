import path from "node:path";
import { expect, test } from "@playwright/test";

const apiBaseUrl = process.env.LIVE_API_URL ?? "http://127.0.0.1:8000";
const screenshotDir = process.env.LIVE_SCREENSHOT_DIR ?? "";

test.describe("Live Zero-Mock Full-Stack Investigator Journey", () => {
  test.skip(
    !process.env.LIVE_E2E,
    "Set LIVE_E2E=1 with live FastAPI + seeded SQLite/PostgreSQL backend to run unmocked E2E"
  );

  test("completes end-to-end triage, TraceLab graph load, SAR pinning, feedback persistence, SAR export, and metrics telemetry", async ({
    page,
    request,
  }, testInfo) => {
    const shouldSaveScreenshots =
      Boolean(screenshotDir) && testInfo.project.name === "chromium-1440";

    await page.goto("/");

    await expect(page.locator(".fc-brand-title")).toHaveText("Investigator Workbench");
    await expect(
      page.getByRole("heading", { name: "Vụ án: canvas_vn_01" })
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("SQL Storage")).toBeVisible();
    await expect(page.getByTestId("trace-graph-container")).toBeVisible();
    await expect(page.getByTestId("inspector-drawer")).toBeVisible();
    await expect(page.locator("[data-node-id='hub']")).toBeVisible();
    await expect(page.locator("[data-node-id='shell']")).toBeVisible();
    await expect(page.getByTestId("toggle-case-queue")).toContainText("(5)", {
      timeout: 10000,
    });
    await page.waitForTimeout(350);

    if (shouldSaveScreenshots) {
      await page.screenshot({
        path: path.join(screenshotDir, "ui-command-center-canvas.png"),
        fullPage: false,
      });
    }

    await page.getByTestId("toggle-case-queue").click();
    const queuePanel = page.getByTestId("case-queue-panel");
    await expect(queuePanel).toBeVisible();
    await expect(page.getByTestId("kpi-total-cases")).toHaveText("5");
    await expect(queuePanel.locator("tbody tr")).toHaveCount(5);
    await expect(page.getByTestId("case-queue-row-canvas_vn_01")).toBeVisible();

    const amlRows = queuePanel.locator("tr[data-testid^='case-queue-row-alert:']");
    await expect(amlRows).toHaveCount(4);

    if (shouldSaveScreenshots) {
      await page.screenshot({
        path: path.join(screenshotDir, "ui-case-triage-queue.png"),
        fullPage: false,
      });
    }

    const firstAmlAttr = await amlRows.first().getAttribute("data-testid");
    expect(firstAmlAttr).toBeTruthy();
    const amlCaseId = (firstAmlAttr ?? "").replace("case-queue-row-", "");
    expect(amlCaseId.startsWith("alert:")).toBe(true);

    await amlRows.first().click();
    await expect(queuePanel).toBeHidden();
    await expect(
      page.getByRole("heading", { name: `Vụ án: ${amlCaseId}` })
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByTestId("trace-graph-container")).toBeVisible();
    await expect(page.locator("[data-testid^='evidence-item-']").first()).toBeVisible();
    expect(
      await page.locator("[data-testid^='evidence-item-']").count()
    ).toBeGreaterThanOrEqual(3);
    await expect(page.getByText("SUPPORTING").first()).toBeVisible();
    await expect(page.getByText("MITIGATING").first()).toBeVisible();

    const analystInput = page.locator("input[placeholder*='analyst_01']");
    await analystInput.fill("investigator_vn");

    const entityListSummary = page.locator("summary", {
      hasText: "Danh sách thực thể và giao dịch",
    });
    await entityListSummary.click();
    const firstEdgeEntry = page
      .getByTestId("inspector-drawer")
      .locator("details > div > div")
      .filter({ hasText: "→" })
      .first();
    if (await firstEdgeEntry.isVisible()) {
      await firstEdgeEntry.click();
      const pinBtn = page.getByTestId("pin-toggle-btn");
      await expect(pinBtn).toBeEnabled();
      if ((await pinBtn.getAttribute("aria-pressed")) === "false") {
        await pinBtn.click();
      }
      await expect(pinBtn).toHaveAttribute("aria-pressed", "true", { timeout: 10000 });
      await expect(page.getByText("Đang cập nhật...")).toBeHidden({ timeout: 10000 });
    }

    await page
      .getByLabel("Kết luận xử lý (Disposition):")
      .selectOption("CONFIRMED_SUSPICIOUS");
    const reasonText =
      "Xác nhận luồng giao dịch đáng ngờ qua phân tích đồ thị nhân quả TraceLab trên SQLite.";
    await page.getByLabel("Lý do đánh giá (Rationale) *:").fill(reasonText);

    const [feedbackResp] = await Promise.all([
      page.waitForResponse(
        (res) =>
          res.url().includes(`/cases/${encodeURIComponent(amlCaseId)}/feedback`) &&
          res.request().method() === "POST"
      ),
      page.getByRole("button", { name: "Gửi đánh giá vụ án" }).click(),
    ]);
    expect(feedbackResp.status()).toBe(200);

    await expect(page.getByText("Đã lưu phản hồi thành công!")).toBeVisible({
      timeout: 10000,
    });
    const historyList = page.getByTestId("feedback-history-list");
    await expect(historyList).toContainText("CONFIRMED_SUSPICIOUS");
    await expect(historyList).toContainText("investigator_vn");
    await expect(historyList).toContainText(reasonText);

    const persistedFeedback = await request.get(
      `${apiBaseUrl}/cases/${encodeURIComponent(amlCaseId)}/feedback`
    );
    expect(persistedFeedback.ok()).toBe(true);
    const persistedBody = await persistedFeedback.json();
    expect(persistedBody.success).toBe(true);
    expect(persistedBody.data.items.length).toBeGreaterThanOrEqual(1);
    expect(persistedBody.data.items[0].disposition).toBe("CONFIRMED_SUSPICIOUS");
    expect(persistedBody.data.items[0].analystId).toBe("investigator_vn");

    await page.getByTestId("open-sar-modal").click();
    const sarDialog = page.getByTestId("sar-report-modal");
    await expect(sarDialog).toBeVisible();
    await expect(sarDialog).toHaveJSProperty("open", true);
    await expect(sarDialog.getByText("Bản chính thức (API)")).toBeVisible({
      timeout: 10000,
    });
    const sarPreview = page.getByTestId("sar-markdown-preview");
    await expect(sarPreview).toContainText("Regulatory SAR / STR Forensic Dossier");
    await expect(sarPreview).toContainText(amlCaseId);
    await expect(sarPreview).toContainText("CONFIRMED_SUSPICIOUS");

    if (shouldSaveScreenshots) {
      await page.screenshot({
        path: path.join(screenshotDir, "ui-sar-report-modal.png"),
        fullPage: false,
      });
    }

    await sarDialog.getByRole("button", { name: "Đóng" }).click();
    await expect(sarDialog).toBeHidden();

    const metricsRes = await request.get(`${apiBaseUrl}/metrics`);
    expect(metricsRes.status()).toBe(200);
    const metricsText = await metricsRes.text();
    expect(metricsText).toContain("fincrime_api_requests_total");
    expect(metricsText).toContain('route="/cases"');
    expect(metricsText).toContain('route="/cases/{case_id}/workbench"');
    expect(metricsText).toContain('route="/cases/{case_id}/feedback"');
    expect(metricsText).toContain('route="/cases/{case_id}/sar"');
  });
});

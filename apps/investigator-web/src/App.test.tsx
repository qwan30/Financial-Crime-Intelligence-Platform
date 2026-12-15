import userEvent from "@testing-library/user-event";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { clearSessionAuth, getSessionAuth, WorkbenchData } from "./api";

vi.mock("cytoscape", () => {
  const emptyEl = {
    inside: () => false,
    length: 0,
    renderedPosition: () => ({ x: 0, y: 0 }),
    position: () => ({ x: 0, y: 0 }),
    data: () => {},
  };
  const createCyMock = () => ({
    on: () => {},
    nodes: () => [],
    edges: () => [],
    getElementById: () => emptyEl,
    batch: (fn: () => void) => fn(),
    add: () => emptyEl,
    remove: () => {},
    resize: () => {},
    destroy: () => {},
    fit: () => {},
    layout: () => ({ run: () => {} }),
  });
  return {
    default: () => createCyMock(),
  };
});

function buildMockWorkbench(caseId: string, seedEntity = "hub_seed"): WorkbenchData {
  return {
    case: {
      caseId,
      seedEntity,
      evidenceIds: ["ev-01", "ev-02"],
      traceEdgeIds: ["edge-01"],
      createdAt: "2026-09-08T08:00:00Z",
      snapshotHash: "f".repeat(64),
    },
    evidence: [
      {
        evidenceId: "ev-01",
        category: "DERIVED",
        sourceReference: "trace:summary",
        polarity: "SUPPORTING",
        snapshotTime: "2026-09-08T08:00:00Z",
        generationMethodVersion: "v1.0",
        payloadSummary: "High-velocity fan-in structuring across 5 mule accounts",
        integrityHash: "1".repeat(64),
        confidence: 0.94,
      },
      {
        evidenceId: "ev-02",
        category: "OBSERVED",
        sourceReference: "kyc:corp",
        polarity: "MITIGATING",
        snapshotTime: "2026-09-08T08:05:00Z",
        generationMethodVersion: "v1.0",
        payloadSummary: "Active business registration on file",
        integrityHash: "2".repeat(64),
        confidence: 0.72,
      },
    ],
    trace: {
      nodes: [
        {
          nodeId: seedEntity,
          entityType: "ACCOUNT",
          riskScore: 0.91,
          isSeed: true,
          isContext: false,
          accountHolderName: "Cong ty Thuong Mai X",
          bankShortName: "Vietcombank",
          accountLast4: "8899",
          badge: "SEED_HUB",
        },
      ],
      edges: [
        {
          edgeId: "edge-01",
          source: seedEntity,
          target: "sink_01",
          flowAmount: 185000000,
          relationshipType: "NAPAS_247",
          identityConfidence: 0.96,
          currency: "VND",
          timestamp: "2026-09-08T08:10:00Z",
        },
      ],
      isTruncated: false,
      totalHops: 1,
      hopByNodeId: { [seedEntity]: 0 },
      timeMin: "2026-09-08T08:00:00Z",
      timeMax: "2026-09-08T08:30:00Z",
      unknownTimeEdgeCount: 0,
    },
    hypothesis: {
      hypothesisId: `hyp-${caseId}`,
      caseId,
      status: "HYPOTHESIS_GENERATED",
      summary: "Coordinated pass-through flow detected.",
      claims: [
        {
          claimText: "Rapid consolidation into primary hub account.",
          citedEvidenceIds: ["ev-01"],
        },
      ],
      generatedAt: "2026-09-08T08:15:00Z",
      modelVersion: "deepseek-r1",
    },
    pins: [
      {
        edgeId: "edge-01",
        evidenceId: "ev-pin-01",
        analystId: "analyst_lead",
        typologyTag: "LAYERING",
        updatedAt: "2026-09-08T08:20:00Z",
        transaction: {
          edgeId: "edge-01",
          source: seedEntity,
          target: "sink_01",
          flowAmount: 185000000,
          relationshipType: "NAPAS_247",
          identityConfidence: 0.96,
          currency: "VND",
          timestamp: "2026-09-08T08:10:00Z",
        },
      },
    ],
    pinningAvailable: true,
    hypothesisSnapshotHash: "f".repeat(64),
  };
}

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App Command Center Integration", () => {
  const originalFetch = globalThis.fetch;

  afterEach(() => {
    clearSessionAuth();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("loads Case Queue, filters by disposition/search, and switches active case on row click", async () => {
    const user = userEvent.setup();

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/cases?")) {
        return jsonResponse({
          success: true,
          data: {
            items: [
              {
                caseId: "canvas_vn_01",
                seedEntity: "hub_alpha",
                createdAt: "2026-09-08T08:00:00Z",
                snapshotHash: "a".repeat(64),
                evidenceCount: 2,
                traceEdgeCount: 7,
                maxRiskScore: 0.91,
                totalFlowAmount: 270000000,
                pinCount: 1,
                feedbackCount: 0,
                latestDisposition: null,
                latestAdjudicationStatus: null,
              },
              {
                caseId: "amlsim_case_02",
                seedEntity: "acc_9042",
                createdAt: "2026-09-08T09:00:00Z",
                snapshotHash: "b".repeat(64),
                evidenceCount: 3,
                traceEdgeCount: 12,
                maxRiskScore: 0.84,
                totalFlowAmount: 420000000,
                pinCount: 0,
                feedbackCount: 1,
                latestDisposition: "ESCALATE",
                latestAdjudicationStatus: "PENDING",
              },
            ],
            total: 2,
          },
          error: null,
        });
      }
      if (url.includes("/cases/amlsim_case_02/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("amlsim_case_02", "acc_9042"),
          error: null,
        });
      }
      if (url.includes("/cases/canvas_vn_01/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("canvas_vn_01", "hub_alpha"),
          error: null,
        });
      }
      if (url.endsWith("/feedback")) {
        return jsonResponse({
          success: true,
          data: { caseId: "canvas_vn_01", items: [] },
          error: null,
        });
      }
      return jsonResponse({ success: false, data: null, error: { code: "NOT_FOUND", message: "Not found" } }, 404);
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: canvas_vn_01")).toBeInTheDocument();
    });

    const queueToggle = screen.getByTestId("toggle-case-queue");
    expect(queueToggle).toHaveTextContent("(2)");
    await user.click(queueToggle);

    const queuePanel = screen.getByTestId("case-queue-panel");
    expect(within(queuePanel).getByTestId("kpi-total-cases")).toHaveTextContent("2");
    expect(within(queuePanel).getByTestId("kpi-unreviewed-cases")).toHaveTextContent("1");
    expect(within(queuePanel).getByTestId("kpi-high-risk-cases")).toHaveTextContent("2");
    expect(within(queuePanel).getByTestId("kpi-pinned-cases")).toHaveTextContent("1");

    const region = within(queuePanel).getByTestId("case-queue-table-region");
    expect(region).toHaveAttribute("role", "region");
    expect(region).toHaveAttribute("tabindex", "0");

    await user.click(within(queuePanel).getByTestId("queue-filter-ESCALATE"));
    expect(within(queuePanel).queryByTestId("case-queue-row-canvas_vn_01")).not.toBeInTheDocument();
    expect(within(queuePanel).getByTestId("case-queue-row-amlsim_case_02")).toBeInTheDocument();

    await user.click(within(queuePanel).getByTestId("case-queue-row-amlsim_case_02"));

    await waitFor(() => {
      expect(screen.getByText("Vụ án: amlsim_case_02")).toBeInTheDocument();
      expect(screen.getByTestId("seed-entity")).toHaveTextContent("Mục tiêu: acc_9042");
    });
  });

  it("automatically loads first seeded queue case when default canvas_vn_01 returns CASE_NOT_FOUND", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/cases?")) {
        return jsonResponse({
          success: true,
          data: {
            items: [
              {
                caseId: "amlsim_seeded_01",
                seedEntity: "acct_seed_77",
                createdAt: "2026-09-08T08:00:00Z",
                snapshotHash: "c".repeat(64),
                evidenceCount: 3,
                traceEdgeCount: 8,
                maxRiskScore: 0.95,
                totalFlowAmount: 510000000,
                pinCount: 0,
                feedbackCount: 0,
                latestDisposition: null,
                latestAdjudicationStatus: null,
              },
            ],
            total: 1,
          },
          error: null,
        });
      }
      if (url.includes("/cases/canvas_vn_01/workbench")) {
        return jsonResponse(
          {
            success: false,
            data: null,
            error: { code: "CASE_NOT_FOUND", message: "Case canvas_vn_01 not found" },
          },
          404
        );
      }
      if (url.includes("/cases/amlsim_seeded_01/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("amlsim_seeded_01", "acct_seed_77"),
          error: null,
        });
      }
      return jsonResponse({
        success: true,
        data: { caseId: "amlsim_seeded_01", items: [] },
        error: null,
      });
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: amlsim_seeded_01")).toBeInTheDocument();
    });
    expect(screen.getByTestId("seed-entity")).toHaveTextContent("Mục tiêu: acct_seed_77");
  });

  it("opens native SAR modal via showModal(), renders fallback Markdown when /sar is unmocked, and resets returnValue on close", async () => {
    const user = userEvent.setup();
    const showModalSpy = vi.spyOn(HTMLDialogElement.prototype, "showModal");

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("canvas_vn_01", "hub_sar"),
          error: null,
        });
      }
      return jsonResponse(
        { success: false, data: null, error: { code: "NOT_MOCKED", message: "Unmocked" } },
        404
      );
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: canvas_vn_01")).toBeInTheDocument();
    });

    const sarModal = screen.getByTestId("sar-report-modal") as HTMLDialogElement;
    expect(sarModal).not.toHaveAttribute("role");
    expect(sarModal).not.toHaveAttribute("aria-modal");

    await user.click(screen.getByTestId("open-sar-modal"));
    expect(showModalSpy).toHaveBeenCalled();
    expect(sarModal).toHaveAttribute("open");

    const preview = screen.getByTestId("sar-markdown-preview");
    expect(preview).toHaveTextContent("HỒ SƠ BÁO CÁO GIAO DỊCH ĐÁNG NGỜ (SAR / STR): canvas_vn_01");
    expect(preview).toHaveTextContent("edge-01");

    await user.click(within(sarModal).getByRole("button", { name: "Đóng" }));
    expect(sarModal).not.toHaveAttribute("open");
    expect(sarModal.returnValue).toBe("");
  });

  it("renders official backend SAR dossier when /sar responds and copies Markdown to clipboard", async () => {
    const user = userEvent.setup();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("canvas_vn_01", "hub_official"),
          error: null,
        });
      }
      if (url.endsWith("/sar")) {
        return jsonResponse({
          success: true,
          data: {
            caseId: "canvas_vn_01",
            generatedAt: "2026-09-08T12:00:00Z",
            seedEntity: "hub_official",
            snapshotHash: "f".repeat(64),
            pinCount: 4,
            totalPinnedAmount: 950000000,
            supportingEvidenceCount: 5,
            mitigatingEvidenceCount: 1,
            latestDisposition: "CONFIRMED_SUSPICIOUS",
            hypothesisStatus: "HYPOTHESIS_GENERATED",
            hypothesisSummary: "Official backend SAR summary",
            markdownReport: "# OFFICIAL REGULATORY SAR DOSSIER: canvas_vn_01\nVerified hash.",
          },
          error: null,
        });
      }
      return jsonResponse({ success: true, data: { items: [], total: 0 }, error: null });
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: canvas_vn_01")).toBeInTheDocument();
    });

    await user.click(screen.getByTestId("open-sar-modal"));

    await waitFor(() => {
      expect(screen.getByTestId("sar-markdown-preview")).toHaveTextContent(
        "# OFFICIAL REGULATORY SAR DOSSIER: canvas_vn_01"
      );
    });
    expect(screen.getByText("Bản chính thức (API)")).toBeInTheDocument();

    await user.click(screen.getByTestId("copy-sar-markdown"));
    expect(writeTextMock).toHaveBeenCalledWith(
      "# OFFICIAL REGULATORY SAR DOSSIER: canvas_vn_01\nVerified hash."
    );
    expect(screen.getByTestId("copy-sar-markdown")).toHaveTextContent("Đã sao chép!");
  });

  it("saves session Analyst ID and Bearer Token via SessionModal and attaches Authorization header on feedback submission", async () => {
    const user = userEvent.setup();
    const showModalSpy = vi.spyOn(HTMLDialogElement.prototype, "showModal");
    const postCalls: Array<{ url: string; init?: RequestInit }> = [];

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (init?.method === "POST") {
        postCalls.push({ url, init });
      }
      if (url.includes("/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("canvas_vn_01", "hub_auth"),
          error: null,
        });
      }
      if (url.endsWith("/feedback") && (!init || !init.method || init.method === "GET")) {
        return jsonResponse({
          success: true,
          data: {
            caseId: "canvas_vn_01",
            items: [
              {
                eventId: "fb-init-1",
                analystId: "analyst_prev",
                caseId: "canvas_vn_01",
                disposition: "INSUFFICIENT_EVIDENCE",
                reason: "Initial triage note",
                createdAt: "2026-09-08T07:00:00Z",
                snapshotHash: "f".repeat(64),
                adjudicationStatus: "PENDING",
              },
            ],
          },
          error: null,
        });
      }
      if (url.endsWith("/feedback") && init?.method === "POST") {
        return jsonResponse({
          success: true,
          data: { status: "recorded", eventId: "fb-new" },
          error: null,
        });
      }
      return jsonResponse({ success: true, data: { items: [], total: 0 }, error: null });
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: canvas_vn_01")).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByTestId("feedback-history-list")).toHaveTextContent("Initial triage note");
    });

    const sessionModal = screen.getByTestId("session-modal") as HTMLDialogElement;
    expect(sessionModal).not.toHaveAttribute("role");
    expect(sessionModal).not.toHaveAttribute("aria-modal");

    await user.click(screen.getByTestId("open-session-modal"));
    expect(showModalSpy).toHaveBeenCalled();

    await user.type(screen.getByTestId("session-analyst-input"), "investigator_minh");
    await user.type(screen.getByTestId("session-token-input"), "bearer-live-secret");
    await user.click(screen.getByTestId("save-session-btn"));

    expect(getSessionAuth()).toEqual({
      analystId: "investigator_minh",
      apiToken: "bearer-live-secret",
    });

    const drawerAnalystInput = screen.getByLabelText(/Mã điều tra viên/) as HTMLInputElement;
    await waitFor(() => {
      expect(drawerAnalystInput.value).toBe("investigator_minh");
    });

    await user.selectOptions(screen.getByLabelText(/Kết luận xử lý/), "CONFIRMED_SUSPICIOUS");
    await user.type(
      screen.getByLabelText(/Lý do đánh giá/),
      "Confirmed layering through shell entity."
    );
    await user.click(screen.getByRole("button", { name: "Gửi đánh giá vụ án" }));

    await waitFor(() => {
      expect(screen.getByText("Đã lưu phản hồi thành công!")).toBeInTheDocument();
    });

    expect(postCalls).toHaveLength(1);
    expect(postCalls[0].url).toBe("/cases/canvas_vn_01/feedback");
    expect(postCalls[0].init?.headers).toEqual(
      expect.objectContaining({
        Authorization: "Bearer bearer-live-secret",
        "Content-Type": "application/json",
      })
    );
    const submittedPayload = JSON.parse(String(postCalls[0].init?.body));
    expect(submittedPayload).toEqual(
      expect.objectContaining({
        analystId: "investigator_minh",
        disposition: "CONFIRMED_SUSPICIOUS",
        reason: "Confirmed layering through shell entity.",
      })
    );

    expect(screen.getByTestId("feedback-history-list")).toHaveTextContent(
      "Confirmed layering through shell entity."
    );
  });

  it("supports segmented InspectorDrawer tabs with default 'all' view and keyboard arrow navigation", async () => {
    const user = userEvent.setup();

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/workbench")) {
        return jsonResponse({
          success: true,
          data: buildMockWorkbench("canvas_vn_01", "hub_tabs"),
          error: null,
        });
      }
      return jsonResponse({ success: true, data: { items: [], total: 0 }, error: null });
    }) as typeof fetch;

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Vụ án: canvas_vn_01")).toBeInTheDocument();
    });

    const allTab = screen.getByTestId("inspector-tab-all");
    const copilotTab = screen.getByTestId("inspector-tab-copilot");
    const feedbackTab = screen.getByTestId("inspector-tab-feedback");

    expect(allTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("inspector-section-selection")).toBeVisible();
    expect(screen.getByTestId("inspector-section-evidence")).toBeVisible();
    expect(screen.getByTestId("inspector-section-copilot")).toBeVisible();
    expect(screen.getByTestId("inspector-section-feedback")).toBeVisible();

    await user.click(copilotTab);
    expect(copilotTab).toHaveAttribute("aria-selected", "true");
    expect(allTab).toHaveAttribute("aria-selected", "false");
    expect(screen.getByTestId("inspector-section-copilot")).toBeVisible();
    expect(screen.getByTestId("inspector-section-selection")).not.toBeVisible();
    expect(screen.getByTestId("inspector-section-evidence")).not.toBeVisible();
    expect(screen.getByTestId("inspector-section-feedback")).not.toBeVisible();

    fireEvent.keyDown(screen.getByTestId("inspector-tablist"), { key: "ArrowRight" });
    expect(feedbackTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("inspector-section-feedback")).toBeVisible();
    expect(screen.getByTestId("inspector-section-copilot")).not.toBeVisible();
  });
});

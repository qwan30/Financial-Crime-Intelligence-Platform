import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CaseQueueItemResponse,
  FeedbackRequest,
  fetchCases,
  fetchWorkbenchData,
  getSessionAuth,
  SessionAuth,
  submitFeedback,
  WorkbenchData,
} from "./api";
import { CaseWorkspace } from "./CaseWorkspace";
import {
  CaseQueuePanel,
  DispositionFilterValue,
} from "./components/CaseQueuePanel";
import { SarReportModal } from "./components/SarReportModal";
import { SessionModal } from "./components/SessionModal";

export function App() {
  const [caseId, setCaseId] = useState("canvas_vn_01");
  const [inputCaseId, setInputCaseId] = useState("canvas_vn_01");
  const [workbenchData, setWorkbenchData] = useState<WorkbenchData | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);

  const [queueItems, setQueueItems] = useState<CaseQueueItemResponse[]>([]);
  const [queueTotal, setQueueTotal] = useState(0);
  const [isQueueLoading, setIsQueueLoading] = useState(false);
  const [isQueueOpen, setIsQueueOpen] = useState(false);
  const [queueSearch, setQueueSearch] = useState("");
  const [queueDisposition, setQueueDisposition] =
    useState<DispositionFilterValue>("ALL");

  const [isSarModalOpen, setIsSarModalOpen] = useState(false);
  const [isSessionModalOpen, setIsSessionModalOpen] = useState(false);
  const [sessionAuth, setSessionAuthState] = useState<SessionAuth>(() =>
    getSessionAuth()
  );

  const hasAutoRedirectedRef = useRef(false);

  const refreshQueue = useCallback((signal?: AbortSignal) => {
    setIsQueueLoading(true);
    return fetchCases({ limit: 50 }, "", signal)
      .then((res) => {
        if (signal?.aborted) return;
        if (res.success && res.data && Array.isArray(res.data.items)) {
          setQueueItems(res.data.items);
          setQueueTotal(
            typeof res.data.total === "number"
              ? res.data.total
              : res.data.items.length
          );
        }
      })
      .catch(() => {
        return;
      })
      .finally(() => {
        if (!signal?.aborted) {
          setIsQueueLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refreshQueue(controller.signal);
    return () => {
      controller.abort();
    };
  }, [refreshQueue]);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setError(null);
    setErrorCode(null);
    setWorkbenchData(null);

    fetchWorkbenchData(caseId, "", controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        if (res.success) {
          setWorkbenchData(res.data);
        } else {
          setErrorCode(res.error.code);
          setError(res.error.message || "Failed to load case workbench");
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        const msg = err instanceof Error ? err.message : "Unknown error";
        setErrorCode("FETCH_ERROR");
        setError(msg);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [caseId]);

  useEffect(() => {
    if (
      !hasAutoRedirectedRef.current &&
      caseId === "canvas_vn_01" &&
      errorCode === "CASE_NOT_FOUND" &&
      queueItems.length > 0
    ) {
      hasAutoRedirectedRef.current = true;
      const firstCaseId = queueItems[0].caseId;
      setError(null);
      setErrorCode(null);
      setInputCaseId(firstCaseId);
      setCaseId(firstCaseId);
    }
  }, [caseId, errorCode, queueItems]);

  const activeQueueItem = useMemo(() => {
    return queueItems.find((item) => item.caseId === caseId) ?? null;
  }, [queueItems, caseId]);

  const handleSelectCase = useCallback((nextCaseId: string) => {
    const trimmed = nextCaseId.trim();
    if (!trimmed) return;
    hasAutoRedirectedRef.current = true;
    setInputCaseId(trimmed);
    setCaseId(trimmed);
    setIsQueueOpen(false);
  }, []);

  const handleSubmitFeedback = useCallback(
    async (feedback: FeedbackRequest) => {
      if (!workbenchData) return;
      const res = await submitFeedback(workbenchData.case.caseId, feedback);
      if (res.success) {
        void refreshQueue();
      }
      return res;
    },
    [workbenchData, refreshQueue]
  );

  return (
    <div className="fc-app-shell">
      <header>
        <nav className="fc-command-header" aria-label="Điều hướng trung tâm điều tra">
          <div className="fc-brand-cluster">
            <span className="fc-brand-mark" aria-hidden="true">
              FC
            </span>
            <span className="fc-brand-title">Investigator Workbench</span>
            <span className="fc-status-pill tone-accent fc-mono">
              {workbenchData ? workbenchData.case.caseId : caseId}
            </span>
            {workbenchData && (
              <>
                <span
                  className={
                    workbenchData.pinningAvailable
                      ? "fc-status-pill tone-low"
                      : "fc-status-pill"
                  }
                >
                  {workbenchData.pinningAvailable ? "SQL Storage" : "Read-Only"}
                </span>
                <span
                  className={
                    workbenchData.hypothesis.status === "HYPOTHESIS_GENERATED"
                      ? "fc-status-pill tone-pin"
                      : "fc-status-pill"
                  }
                >
                  {workbenchData.hypothesis.status === "HYPOTHESIS_GENERATED"
                    ? "AI Copilot"
                    : "Rule Mode"}
                </span>
              </>
            )}
            {sessionAuth.analystId && (
              <span className="fc-status-pill fc-mono">
                ĐTV: {sessionAuth.analystId}
              </span>
            )}
          </div>

          <div className="fc-command-actions">
            <button
              type="button"
              data-testid="toggle-case-queue"
              aria-expanded={isQueueOpen}
              className={`fc-btn ${isQueueOpen ? "fc-btn-active" : ""}`}
              onClick={() => setIsQueueOpen((open) => !open)}
            >
              <span>Hàng đợi Vụ án</span>
              <span className="fc-mono" style={{ fontSize: "11px", opacity: 0.85 }}>
                ({Math.max(queueTotal, queueItems.length)})
              </span>
            </button>

            <form
              className="fc-jump-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (inputCaseId.trim()) {
                  hasAutoRedirectedRef.current = true;
                  setCaseId(inputCaseId.trim());
                }
              }}
            >
              <input
                type="text"
                className="fc-input fc-mono"
                value={inputCaseId}
                onChange={(e) => setInputCaseId(e.target.value)}
                placeholder="Mã vụ án (VD: canvas_vn_01)"
                aria-label="Case ID"
              />
              <button type="submit" className="fc-btn fc-btn-primary">
                Load Case
              </button>
            </form>

            <button
              type="button"
              data-testid="open-sar-modal"
              className="fc-btn"
              disabled={!workbenchData}
              onClick={() => setIsSarModalOpen(true)}
            >
              Xuất Báo cáo SAR
            </button>

            <button
              type="button"
              data-testid="open-session-modal"
              className="fc-btn"
              onClick={() => setIsSessionModalOpen(true)}
            >
              Phiên Điều tra
            </button>
          </div>
        </nav>

        {isQueueOpen && (
          <CaseQueuePanel
            items={queueItems}
            total={queueTotal}
            isLoading={isQueueLoading}
            activeCaseId={caseId}
            searchQuery={queueSearch}
            dispositionFilter={queueDisposition}
            onSearchChange={setQueueSearch}
            onDispositionChange={setQueueDisposition}
            onSelectCase={handleSelectCase}
            onRefresh={() => {
              void refreshQueue();
            }}
            onClose={() => setIsQueueOpen(false)}
          />
        )}

        <SarReportModal
          isOpen={isSarModalOpen}
          workbenchData={workbenchData}
          latestDisposition={activeQueueItem?.latestDisposition ?? null}
          onClose={() => setIsSarModalOpen(false)}
        />

        <SessionModal
          isOpen={isSessionModalOpen}
          onSave={(updatedAuth) => {
            setSessionAuthState(updatedAuth);
            void refreshQueue();
          }}
          onClose={() => setIsSessionModalOpen(false)}
        />
      </header>

      {error ? (
        <main
          style={{
            padding: "24px",
            maxWidth: "760px",
            margin: "40px auto",
            textAlign: "center",
          }}
        >
          <div
            style={{
              background: "var(--fc-bg-card, #10192b)",
              border: "1px solid var(--fc-risk-high, #f43f5e)",
              borderRadius: "var(--fc-radius-lg, 8px)",
              padding: "24px",
            }}
          >
            <h3 style={{ color: "var(--fc-risk-high, #f43f5e)", margin: "0 0 8px 0" }}>
              Lỗi tải hồ sơ vụ án
            </h3>
            <p style={{ color: "var(--fc-text-secondary, #cbd5e1)", margin: 0 }}>
              {error}
            </p>
          </div>
        </main>
      ) : workbenchData ? (
        <CaseWorkspace
          key={workbenchData.case.caseId}
          workbenchData={workbenchData}
          loadFeedbackHistory
          sessionAnalystId={sessionAuth.analystId}
          onSubmitFeedback={handleSubmitFeedback}
          onWorkbenchChange={setWorkbenchData}
        />
      ) : (
        <main
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            height: "100%",
            color: "var(--fc-text-muted, #94a3b8)",
          }}
        >
          <p>{isLoading ? "Đang tải dữ liệu hồ sơ..." : "Chưa tải vụ án"}</p>
        </main>
      )}
    </div>
  );
}

export default App;

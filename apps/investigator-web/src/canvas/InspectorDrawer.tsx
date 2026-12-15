import React, { useId, useMemo, useRef, useState } from "react";
import type {
  CaseResponse,
  Disposition,
  EvidenceResponse,
  FeedbackEnvelope,
  FeedbackEventResponse,
  FeedbackRequest,
  HypothesisResponse,
  PinnedEvidenceResponse,
  TraceEdgeResponse,
  TraceGraphResponse,
  TraceNodeResponse,
  TypologyTag,
} from "../api";
import type { ClusterProjection } from "./ForensicCanvas";
import { formatTransaction, formatVndMillions, Projection, Selection, ViewState } from "./model";

export type InspectorTabKey = "all" | "selection" | "evidence" | "copilot" | "feedback";

const INSPECTOR_TABS: ReadonlyArray<{ key: InspectorTabKey; label: string }> = [
  { key: "all", label: "Tất cả" },
  { key: "selection", label: "Mục chọn" },
  { key: "evidence", label: "Hồ sơ SAR" },
  { key: "copilot", label: "AI Copilot" },
  { key: "feedback", label: "Phán quyết" },
];

export type InspectorDrawerProps = {
  currentCase: CaseResponse;
  evidence: EvidenceResponse[];
  pins: PinnedEvidenceResponse[];
  trace: TraceGraphResponse;
  view: ViewState;
  projection: Projection;
  clusters: ClusterProjection;
  selectedEvidenceId: string | null;
  onSelectEvidence: (evidenceId: string | null) => void;
  onSelection: (selection: Selection) => void;
  analystId: string;
  onAnalystIdChange: (id: string) => void;
  isMutating: boolean;
  pinningAvailable: boolean;
  onTogglePin: (
    edgeId: string,
    isPinned: boolean,
    typologyTag: TypologyTag | null
  ) => Promise<void>;
  onToggleCluster: (clusterId: string) => void;
  onRevealBranch: (edgeIds: string[]) => void;
  hypothesis: HypothesisResponse;
  isRefreshingHypothesis: boolean;
  hypothesisSnapshotHash: string | null;
  feedbackHistory?: FeedbackEventResponse[];
  onSubmitFeedback?: (feedback: FeedbackRequest) => Promise<FeedbackEnvelope | void>;
  onMoveNode?: (dx: number, dy: number) => void;
};

function dispositionToneClass(disposition: string): string {
  switch (disposition) {
    case "CONFIRMED_SUSPICIOUS":
      return "fc-status-pill tone-high";
    case "ESCALATE":
      return "fc-status-pill tone-med";
    case "FALSE_POSITIVE":
      return "fc-status-pill tone-low";
    default:
      return "fc-status-pill tone-accent";
  }
}

function riskBarColor(score: number): string {
  if (score >= 0.8) return "var(--fc-risk-high, #f43f5e)";
  if (score >= 0.5) return "var(--fc-risk-med, #f59e0b)";
  return "var(--fc-risk-low, #10b981)";
}

function formatEventTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const InspectorDrawer: React.FC<InspectorDrawerProps> = ({
  currentCase,
  evidence,
  pins,
  trace,
  view,
  projection,
  clusters,
  selectedEvidenceId,
  onSelectEvidence,
  onSelection,
  analystId,
  onAnalystIdChange,
  isMutating,
  pinningAvailable,
  onTogglePin,
  onToggleCluster,
  onRevealBranch,
  hypothesis,
  isRefreshingHypothesis,
  hypothesisSnapshotHash,
  feedbackHistory = [],
  onSubmitFeedback,
  onMoveNode,
}) => {
  const analystInputId = useId();
  const dispositionSelectId = useId();
  const rationaleTextareaId = useId();
  const tabBaseId = useId();

  const [activeTab, setActiveTab] = useState<InspectorTabKey>("all");
  const tabRefs = useRef<Record<InspectorTabKey, HTMLButtonElement | null>>({
    all: null,
    selection: null,
    evidence: null,
    copilot: null,
    feedback: null,
  });

  const [hashCopied, setHashCopied] = useState(false);
  const [disposition, setDisposition] = useState<Disposition>("CONFIRMED_SUSPICIOUS");
  const [rationale, setRationale] = useState("");
  const [feedbackError, setFeedbackError] = useState<string | null>(null);
  const [feedbackSuccess, setFeedbackSuccess] = useState(false);
  const [isSubmittingFeedback, setIsSubmittingFeedback] = useState(false);
  const [selectedEdgeTag, setSelectedEdgeTag] = useState<TypologyTag | null>(null);

  const selectedNode: TraceNodeResponse | undefined = useMemo(() => {
    if (view.selection?.kind === "node") {
      return trace.nodes.find((n) => n.nodeId === view.selection?.id);
    }
    return undefined;
  }, [view.selection, trace.nodes]);

  const selectedEdge: TraceEdgeResponse | undefined = useMemo(() => {
    if (view.selection?.kind === "edge") {
      const e = trace.edges.find((item) => item.edgeId === view.selection?.id);
      if (e) return e;
      const p = pins.find((item) => item.edgeId === view.selection?.id);
      if (p) return p.transaction;
    }
    return undefined;
  }, [view.selection, trace.edges, pins]);

  const selectedCluster = useMemo(() => {
    if (view.selection?.kind === "cluster") {
      return clusters.clusters.find((c) => c.id === view.selection?.id);
    }
    return undefined;
  }, [view.selection, clusters.clusters]);

  const isSelectedEdgePinned = useMemo(() => {
    if (!selectedEdge) return false;
    return pins.some((p) => p.edgeId === selectedEdge.edgeId);
  }, [selectedEdge, pins]);

  const currentPinOfSelectedEdge = useMemo(() => {
    if (!selectedEdge) return undefined;
    return pins.find((p) => p.edgeId === selectedEdge.edgeId);
  }, [selectedEdge, pins]);

  const selectTabAndFocus = (nextKey: InspectorTabKey, focusTab: boolean) => {
    setActiveTab(nextKey);
    const btn = tabRefs.current[nextKey];
    if (btn) {
      if (focusTab) {
        btn.focus();
      }
      if (typeof btn.scrollIntoView === "function") {
        btn.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
    }
  };

  const handleTabKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const idx = INSPECTOR_TABS.findIndex((t) => t.key === activeTab);
    if (idx < 0) return;

    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = INSPECTOR_TABS[(idx + 1) % INSPECTOR_TABS.length];
      selectTabAndFocus(next.key, true);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = INSPECTOR_TABS[(idx - 1 + INSPECTOR_TABS.length) % INSPECTOR_TABS.length];
      selectTabAndFocus(prev.key, true);
    } else if (e.key === "Home") {
      e.preventDefault();
      selectTabAndFocus(INSPECTOR_TABS[0].key, true);
    } else if (e.key === "End") {
      e.preventDefault();
      selectTabAndFocus(INSPECTOR_TABS[INSPECTOR_TABS.length - 1].key, true);
    }
  };

  const handleCopyHash = async () => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(currentCase.snapshotHash);
      }
      setHashCopied(true);
      window.setTimeout(() => setHashCopied(false), 2000);
    } catch {
      setHashCopied(false);
    }
  };

  const handleFeedbackSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!analystId.trim()) {
      setFeedbackError("Vui lòng nhập Mã điều tra viên (Analyst ID)");
      return;
    }
    if (!rationale.trim()) {
      setFeedbackError("Vui lòng nhập Lý do đánh giá");
      return;
    }

    setIsSubmittingFeedback(true);
    setFeedbackError(null);

    const payload: FeedbackRequest = {
      eventId: `fb-${Date.now()}`,
      analystId: analystId.trim(),
      disposition,
      reason: rationale.trim(),
      createdAt: new Date().toISOString(),
      modelVersion: hypothesis.modelVersion ?? null,
      snapshotHash: currentCase.snapshotHash,
    };

    try {
      if (onSubmitFeedback) {
        const res = await onSubmitFeedback(payload);
        if (res && !res.success) {
          setFeedbackError(res.error.message || "Gửi phản hồi thất bại");
          return;
        }
      }
      setFeedbackSuccess(true);
      setRationale("");
      setTimeout(() => setFeedbackSuccess(false), 4000);
    } catch (err: unknown) {
      setFeedbackError(err instanceof Error ? err.message : "Gửi phản hồi thất bại");
    } finally {
      setIsSubmittingFeedback(false);
    }
  };

  const showSelection = activeTab === "all" || activeTab === "selection";
  const showEvidence = activeTab === "all" || activeTab === "evidence";
  const showCopilot = activeTab === "all" || activeTab === "copilot";
  const showFeedback = activeTab === "all" || activeTab === "feedback";

  return (
    <aside
      className="inspector-drawer"
      data-testid="inspector-drawer"
      style={{
        width: "100%",
        height: "100%",
        overflowY: "auto",
        background: "var(--fc-bg-panel, #0b111e)",
        borderLeft: "1px solid var(--fc-border, #1e2d45)",
        color: "var(--fc-text-primary, #f1f5f9)",
        fontSize: "13px",
        boxSizing: "border-box",
        padding: "0 20px 20px",
        display: "flex",
        flexDirection: "column",
        gap: "18px",
      }}
    >
      <div
        role="tablist"
        aria-label="Phân vùng bảng điều tra"
        className="fc-tablist"
        data-testid="inspector-tablist"
        onKeyDown={handleTabKeyDown}
      >
        {INSPECTOR_TABS.map((tab) => {
          const isSelected = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              ref={(el) => {
                tabRefs.current[tab.key] = el;
              }}
              id={`${tabBaseId}-tab-${tab.key}`}
              type="button"
              role="tab"
              aria-selected={isSelected}
              tabIndex={isSelected ? 0 : -1}
              data-testid={`inspector-tab-${tab.key}`}
              onClick={() => selectTabAndFocus(tab.key, false)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <section
        style={{
          borderBottom: "1px solid var(--fc-border, #1e2d45)",
          paddingBottom: "12px",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "8px",
            flexWrap: "wrap",
          }}
        >
          <h2
            style={{
              margin: 0,
              fontSize: "16px",
              fontWeight: 700,
              color: "var(--fc-text-primary, #f1f5f9)",
            }}
          >
            Vụ án: {currentCase.caseId}
          </h2>
          <span
            data-testid="seed-entity"
            className="fc-status-pill tone-accent fc-mono"
          >
            Mục tiêu: {currentCase.seedEntity}
          </span>
        </div>

        <div className="fc-hash-bar">
          <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            Hash: <span data-testid="snapshot-hash">{currentCase.snapshotHash}</span>
          </div>
          <button
            type="button"
            className="fc-btn"
            onClick={handleCopyHash}
            aria-label="Sao chép Snapshot Hash"
            style={{
              padding: "2px 7px",
              minBlockSize: "24px",
              fontSize: "10px",
              flexShrink: 0,
            }}
          >
            {hashCopied ? "Đã chép" : "Chép"}
          </button>
        </div>
      </section>

      <div hidden={!showSelection} data-testid="inspector-section-selection">
        <section
          style={{
            borderBottom: "1px solid var(--fc-border, #1e2d45)",
            paddingBottom: "16px",
          }}
        >
          <h3
            style={{
              margin: "0 0 10px 0",
              fontSize: "13px",
              fontWeight: 600,
              color: "var(--fc-text-muted, #94a3b8)",
              textTransform: "uppercase",
              letterSpacing: "0.03em",
            }}
          >
            Chi tiết mục đã chọn
          </h3>

          {selectedNode && (
            <div data-testid="node-detail" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              <div style={{ fontSize: "15px", fontWeight: 700, color: "var(--fc-accent, #38bdf8)" }}>
                {selectedNode.accountHolderName ?? selectedNode.nodeId}
              </div>

              {selectedNode.riskScore !== null && selectedNode.riskScore !== undefined && (
                <div className="fc-risk-meter" style={{ marginBottom: "2px" }}>
                  <span style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                    Mức độ rủi ro:
                  </span>
                  <span className="fc-risk-track" style={{ inlineSize: "84px" }} aria-hidden="true">
                    <span
                      className="fc-risk-fill"
                      style={{
                        inlineSize: `${Math.max(4, Math.min(100, Math.round(selectedNode.riskScore * 100)))}%`,
                        backgroundColor: riskBarColor(selectedNode.riskScore),
                      }}
                    />
                  </span>
                  <span className="fc-mono" style={{ fontSize: "12px", fontWeight: 700 }}>
                    {selectedNode.riskScore.toFixed(2)}
                  </span>
                </div>
              )}

              <div
                className="fc-tabular"
                style={{
                  display: "grid",
                  gridTemplateColumns: "1fr 1fr",
                  gap: "6px",
                  fontSize: "12px",
                  color: "var(--fc-text-secondary, #cbd5e1)",
                }}
              >
                <div><strong>Ngân hàng:</strong> {selectedNode.bankShortName ?? "Chưa có dữ liệu"}</div>
                <div><strong>Số tài khoản:</strong> •••• {selectedNode.accountLast4 ?? "----"}</div>
                <div>
                  <strong>Điểm rủi ro:</strong>{" "}
                  {selectedNode.riskScore !== null ? selectedNode.riskScore.toFixed(2) : "Chưa có dữ liệu"}
                </div>
                <div><strong>Khoảng cách:</strong> {trace.hopByNodeId[selectedNode.nodeId] ?? 1} hop</div>
                <div><strong>Huy hiệu:</strong> {selectedNode.badge ?? (selectedNode.isSeed ? "SEED_HUB" : "Chưa có")}</div>
                <div><strong>Loại:</strong> {selectedNode.entityType}</div>
              </div>

              {projection.amountHiddenByNode.has(selectedNode.nodeId) && (
                <div
                  style={{
                    marginTop: "6px",
                    background: "var(--fc-bg-card, #10192b)",
                    border: "1px solid var(--fc-border, #1e2d45)",
                    borderRadius: "var(--fc-radius-md, 6px)",
                    padding: "8px 10px",
                  }}
                >
                  <div
                    className="fc-tabular"
                    style={{
                      color: "var(--fc-risk-med, #f59e0b)",
                      fontWeight: 600,
                      fontSize: "12px",
                      marginBottom: "6px",
                    }}
                  >
                    Có {projection.amountHiddenByNode.get(selectedNode.nodeId)?.edgeIds.length} giao dịch bị ẩn (Tổng:{" "}
                    {formatVndMillions(projection.amountHiddenByNode.get(selectedNode.nodeId)!.amountVnd)})
                  </div>
                  <button
                    type="button"
                    className="fc-btn fc-btn-primary"
                    onClick={() => {
                      const edgeIds = projection.amountHiddenByNode.get(selectedNode.nodeId)?.edgeIds ?? [];
                      onRevealBranch(edgeIds);
                    }}
                  >
                    Ghim hiển thị nhánh này
                  </button>
                </div>
              )}

              {onMoveNode && (
                <div style={{ display: "flex", gap: "4px", marginTop: "6px", alignItems: "center" }}>
                  <span style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                    Di chuyển (10px):
                  </span>
                  <button type="button" className="fc-btn" onClick={() => onMoveNode(0, -10)} style={{ padding: "2px 7px", minBlockSize: "24px", fontSize: "11px" }}>▲</button>
                  <button type="button" className="fc-btn" onClick={() => onMoveNode(0, 10)} style={{ padding: "2px 7px", minBlockSize: "24px", fontSize: "11px" }}>▼</button>
                  <button type="button" className="fc-btn" onClick={() => onMoveNode(-10, 0)} style={{ padding: "2px 7px", minBlockSize: "24px", fontSize: "11px" }}>◀</button>
                  <button type="button" className="fc-btn" onClick={() => onMoveNode(10, 0)} style={{ padding: "2px 7px", minBlockSize: "24px", fontSize: "11px" }}>▶</button>
                </div>
              )}
            </div>
          )}

          {selectedEdge && (
            <div data-testid="edge-detail" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span
                  className="fc-mono"
                  style={{
                    fontWeight: 700,
                    color: isSelectedEdgePinned
                      ? "var(--fc-pin, #c084fc)"
                      : "var(--fc-accent, #38bdf8)",
                  }}
                >
                  {selectedEdge.edgeId}
                </span>
                {isSelectedEdgePinned && (
                  <span className="fc-status-pill tone-pin">GHIM SAR</span>
                )}
              </div>
              <div
                className="fc-tabular"
                style={{ fontSize: "12px", color: "var(--fc-text-secondary, #cbd5e1)" }}
              >
                <div><strong>Từ:</strong> {selectedEdge.source} → <strong>Đến:</strong> {selectedEdge.target}</div>
                <div>
                  <strong>Số tiền:</strong> {formatTransaction(selectedEdge)} (
                  {selectedEdge.flowAmount.toLocaleString()} {selectedEdge.currency ?? "VND"})
                </div>
                <div>
                  <strong>Quan hệ:</strong> {selectedEdge.relationshipType} (
                  {((selectedEdge.identityConfidence ?? 1) * 100).toFixed(0)}%)
                </div>
                <div>
                  <strong>Thời gian:</strong>{" "}
                  {selectedEdge.timestamp
                    ? new Date(selectedEdge.timestamp).toLocaleString("vi-VN", {
                        timeZone: "Asia/Ho_Chi_Minh",
                      })
                    : "Chưa có dữ liệu"}
                </div>
              </div>

              <div style={{ marginTop: "4px" }}>
                <label
                  style={{
                    fontSize: "11px",
                    color: "var(--fc-text-muted, #94a3b8)",
                    display: "block",
                    marginBottom: "3px",
                  }}
                >
                  Gán nhãn hành vi điều tra:
                </label>
                <select
                  value={selectedEdgeTag ?? currentPinOfSelectedEdge?.typologyTag ?? ""}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSelectedEdgeTag(val ? (val as TypologyTag) : null);
                  }}
                  disabled={isMutating}
                  className="fc-input"
                  style={{ width: "100%" }}
                >
                  <option value="">-- Không phân loại --</option>
                  <option value="SEED_HUB">SEED / HUB (Điểm tập trung)</option>
                  <option value="SMURFING">SMURFING (Nạp tiền nhỏ lẻ)</option>
                  <option value="SHELL_CORP">SHELL CORP (Công ty bình phong)</option>
                  <option value="LAYERING">LAYERING (Phân tầng rửa tiền)</option>
                  <option value="CASHOUT">CASHOUT (Rút tiền mặt)</option>
                  <option value="CRYPTO_OTC">CRYPTO OTC (Tiền mã hóa)</option>
                  <option value="BENIGN">BENIGN (Hợp pháp / Thông thường)</option>
                </select>
              </div>

              <div style={{ marginTop: "6px" }}>
                <button
                  type="button"
                  data-testid="pin-toggle-btn"
                  disabled={isMutating || !pinningAvailable || !analystId.trim()}
                  aria-pressed={isSelectedEdgePinned}
                  onClick={async () => {
                    const tag = selectedEdgeTag ?? currentPinOfSelectedEdge?.typologyTag ?? null;
                    await onTogglePin(selectedEdge.edgeId, !isSelectedEdgePinned, tag);
                  }}
                  className={`fc-btn ${isSelectedEdgePinned ? "fc-btn-pin-outline" : "fc-btn-pin"}`}
                  style={{ width: "100%", padding: "8px 12px" }}
                >
                  {isMutating
                    ? "Đang lưu..."
                    : isSelectedEdgePinned
                    ? "Bỏ ghim khỏi Hồ Sơ SAR"
                    : "Ghim Giao Dịch Này vào Hồ Sơ SAR"}
                </button>
                {!analystId.trim() && (
                  <div style={{ fontSize: "11px", color: "var(--fc-risk-med, #f59e0b)", marginTop: "4px" }}>
                    * Nhập Mã điều tra viên bên dưới để kích hoạt ghim SAR
                  </div>
                )}
                {!pinningAvailable && (
                  <div style={{ fontSize: "11px", color: "var(--fc-risk-high, #f43f5e)", marginTop: "4px" }}>
                    * Lưu trữ SAR không khả dụng (PostgreSQL chưa cấu hình)
                  </div>
                )}
              </div>
            </div>
          )}

          {selectedCluster && (
            <div data-testid="cluster-detail" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              <div className="fc-tabular" style={{ fontWeight: 700, color: "var(--fc-risk-med, #f59e0b)" }}>
                Cụm {selectedCluster.memberNodeIds.length} Con la Nạp tiền • Tổng: {formatVndMillions(selectedCluster.amountVnd)}
              </div>
              <div style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                Nhóm hành vi cùng mẫu; không phải kết luận tội phạm
              </div>
              <button
                type="button"
                className="fc-btn"
                onClick={() => onToggleCluster(selectedCluster.id)}
              >
                {view.expandedClusterIds.has(selectedCluster.id) ? "Thu gọn cụm" : "Mở rộng cụm"}
              </button>
              <div style={{ marginTop: "4px" }}>
                <strong style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                  Tài khoản thành viên:
                </strong>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "4px", marginTop: "4px" }}>
                  {selectedCluster.memberNodeIds.map((mid) => (
                    <button
                      key={mid}
                      type="button"
                      className="fc-btn fc-mono"
                      onClick={() => {
                        onSelection({ kind: "node", id: mid });
                      }}
                      style={{ padding: "2px 6px", minBlockSize: "24px", fontSize: "11px" }}
                    >
                      {mid}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {!selectedNode && !selectedEdge && !selectedCluster && (
            <div style={{ color: "var(--fc-text-muted, #94a3b8)", fontStyle: "italic", fontSize: "12px" }}>
              Chọn một nút hoặc giao dịch trên đồ thị để xem chi tiết.
            </div>
          )}
        </section>
      </div>

      <div hidden={!showEvidence} data-testid="inspector-section-evidence">
        <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
          <section
            style={{
              borderBottom: "1px solid var(--fc-border, #1e2d45)",
              paddingBottom: "16px",
            }}
          >
            <h3
              style={{
                margin: "0 0 10px 0",
                fontSize: "14px",
                fontWeight: 600,
                color: "var(--fc-pin, #c084fc)",
              }}
            >
              Chứng cứ đã ghim ({pins.length})
            </h3>
            {pins.length === 0 ? (
              <div style={{ color: "var(--fc-text-muted, #94a3b8)", fontSize: "12px" }}>
                Chưa có giao dịch nào được ghim vào hồ sơ SAR.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                {pins.map((p) => (
                  <div
                    key={p.edgeId}
                    onClick={() => onSelection({ kind: "edge", id: p.edgeId })}
                    style={{
                      background:
                        view.selection?.kind === "edge" && view.selection.id === p.edgeId
                          ? "var(--fc-pin-dim, rgba(192, 132, 252, 0.16))"
                          : "var(--fc-bg-card, #10192b)",
                      border: "1px solid rgba(192, 132, 252, 0.4)",
                      borderRadius: "var(--fc-radius-md, 6px)",
                      padding: "8px 10px",
                      cursor: "pointer",
                      transition: "background-color 0.15s ease-out",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span className="fc-mono" style={{ fontWeight: 600, color: "var(--fc-text-primary, #f1f5f9)" }}>
                        {p.edgeId}
                      </span>
                      <span
                        style={{
                          fontSize: "10px",
                          background: "var(--fc-pin, #c084fc)",
                          color: "#090612",
                          fontWeight: 700,
                          padding: "1px 5px",
                          borderRadius: "2px",
                        }}
                      >
                        GHIM SAR
                      </span>
                    </div>
                    <div className="fc-tabular" style={{ fontSize: "11px", color: "var(--fc-text-secondary, #cbd5e1)", marginTop: "3px" }}>
                      {p.transaction.source} → {p.transaction.target}: {formatVndMillions(BigInt(Math.round(p.transaction.flowAmount)))}
                    </div>
                    <div
                      style={{
                        fontSize: "10px",
                        color: "var(--fc-text-muted, #94a3b8)",
                        marginTop: "3px",
                        display: "flex",
                        justifyContent: "space-between",
                      }}
                    >
                      <span>ĐTV: {p.analystId}</span>
                      {p.typologyTag && <span style={{ color: "var(--fc-pin, #c084fc)", fontWeight: 600 }}>{p.typologyTag}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section
            style={{
              borderBottom: "1px solid var(--fc-border, #1e2d45)",
              paddingBottom: "16px",
            }}
          >
            <h3
              style={{
                margin: "0 0 10px 0",
                fontSize: "14px",
                fontWeight: 600,
                color: "var(--fc-accent, #38bdf8)",
              }}
            >
              Dòng thời gian chứng cứ ({evidence.length})
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              {evidence.map((item) => {
                const isSelected = selectedEvidenceId === item.evidenceId;
                const isSupporting = item.polarity === "SUPPORTING";
                return (
                  <div
                    key={item.evidenceId}
                    data-testid={`evidence-item-${item.evidenceId}`}
                    onClick={() => onSelectEvidence(item.evidenceId)}
                    style={{
                      background: isSelected
                        ? "var(--fc-accent-dim, rgba(56, 189, 248, 0.14))"
                        : "var(--fc-bg-card, #10192b)",
                      border: isSelected
                        ? "1px solid var(--fc-accent, #38bdf8)"
                        : "1px solid var(--fc-border, #1e2d45)",
                      borderRadius: "var(--fc-radius-md, 6px)",
                      padding: "8px 10px",
                      cursor: "pointer",
                      transition: "border-color 0.15s ease-out, background-color 0.15s ease-out",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span className="fc-mono" style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                        {item.evidenceId}
                      </span>
                      <span
                        data-testid={`polarity-badge-${item.evidenceId}`}
                        className={isSupporting ? "fc-status-pill tone-low" : "fc-status-pill tone-accent"}
                      >
                        {item.polarity}
                      </span>
                    </div>
                    <div style={{ fontSize: "12px", color: "var(--fc-text-primary, #f1f5f9)", marginTop: "5px", lineHeight: 1.45 }}>
                      {item.payloadSummary}
                    </div>
                    <div
                      className="fc-tabular"
                      style={{
                        fontSize: "10px",
                        color: "var(--fc-text-muted, #94a3b8)",
                        marginTop: "5px",
                        display: "flex",
                        justifyContent: "space-between",
                      }}
                    >
                      <span>Tham chiếu: {item.sourceReference}</span>
                      {item.confidence !== null && item.confidence !== undefined && (
                        <span>Độ tin cậy: {(item.confidence * 100).toFixed(0)}%</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      </div>

      <div hidden={!showCopilot} data-testid="inspector-section-copilot">
        <section
          style={{
            borderBottom: "1px solid var(--fc-border, #1e2d45)",
            paddingBottom: "16px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px", gap: "8px" }}>
            <h3 style={{ margin: 0, fontSize: "14px", fontWeight: 600, color: "var(--fc-pin, #c084fc)" }}>
              Giả thuyết điều tra (AI Copilot)
            </h3>
            <span
              data-testid={`status-badge-${hypothesis.status}`}
              className={
                hypothesis.status === "HYPOTHESIS_GENERATED"
                  ? "fc-status-pill tone-pin"
                  : "fc-status-pill"
              }
            >
              {isRefreshingHypothesis ? "Đang cập nhật..." : hypothesis.status}
            </span>
          </div>

          {hypothesisSnapshotHash && hypothesisSnapshotHash !== currentCase.snapshotHash && (
            <div style={{ fontSize: "11px", color: "var(--fc-risk-med, #f59e0b)", marginBottom: "6px" }}>
              * Giả thuyết cho snapshot trước; đang đồng bộ snapshot mới
            </div>
          )}

          <div
            style={{
              fontSize: "12px",
              color: "var(--fc-text-secondary, #cbd5e1)",
              lineHeight: 1.55,
              background: "var(--fc-bg-card, #10192b)",
              border: "1px solid var(--fc-border, #1e2d45)",
              padding: "9px 11px",
              borderRadius: "var(--fc-radius-md, 6px)",
            }}
          >
            {hypothesis.summary}
          </div>

          {hypothesis.claims && hypothesis.claims.length > 0 && (
            <div style={{ marginTop: "10px", display: "flex", flexDirection: "column", gap: "6px" }}>
              <strong style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                Nhận định trọng yếu:
              </strong>
              {hypothesis.claims.map((claim, idx) => (
                <div
                  key={idx}
                  style={{
                    fontSize: "12px",
                    color: "var(--fc-text-primary, #f1f5f9)",
                    background: "var(--fc-bg-card, #10192b)",
                    border: "1px solid var(--fc-border, #1e2d45)",
                    padding: "7px 9px",
                    borderRadius: "var(--fc-radius-sm, 4px)",
                  }}
                >
                  <div>{claim.claimText}</div>
                  {claim.citedEvidenceIds && claim.citedEvidenceIds.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "4px", marginTop: "5px" }}>
                      {claim.citedEvidenceIds.map((cid) => (
                        <button
                          key={cid}
                          type="button"
                          onClick={() => onSelectEvidence(cid)}
                          className="fc-mono"
                          style={{
                            background: "var(--fc-accent-dim, rgba(56, 189, 248, 0.14))",
                            color: "var(--fc-accent, #38bdf8)",
                            border: "1px solid var(--fc-accent-border, rgba(56, 189, 248, 0.38))",
                            borderRadius: "var(--fc-radius-xs, 3px)",
                            padding: "1px 5px",
                            minBlockSize: "24px",
                            fontSize: "10px",
                            cursor: "pointer",
                          }}
                        >
                          [{cid}]
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <div hidden={!showFeedback} data-testid="inspector-section-feedback">
        <section
          style={{
            borderBottom: "1px solid var(--fc-border, #1e2d45)",
            paddingBottom: "16px",
          }}
        >
          <h3 style={{ margin: "0 0 10px 0", fontSize: "14px", fontWeight: 600, color: "var(--fc-text-primary, #f1f5f9)" }}>
            Phản hồi của điều tra viên
          </h3>
          <form onSubmit={handleFeedbackSubmit} style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            <div>
              <label
                htmlFor={analystInputId}
                style={{ display: "block", fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)", marginBottom: "3px" }}
              >
                Mã điều tra viên (Analyst ID) *:
              </label>
              <input
                id={analystInputId}
                type="text"
                placeholder="VD: analyst_01"
                value={analystId}
                onChange={(e) => onAnalystIdChange(e.target.value)}
                disabled={isMutating || isSubmittingFeedback}
                className="fc-input"
                style={{ width: "100%" }}
              />
            </div>

            <div>
              <label
                htmlFor={dispositionSelectId}
                style={{ display: "block", fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)", marginBottom: "3px" }}
              >
                Kết luận xử lý (Disposition):
              </label>
              <select
                id={dispositionSelectId}
                value={disposition}
                onChange={(e) => setDisposition(e.target.value as Disposition)}
                disabled={isMutating || isSubmittingFeedback}
                className="fc-input"
                style={{ width: "100%" }}
              >
                <option value="CONFIRMED_SUSPICIOUS">CONFIRMED_SUSPICIOUS (Xác nhận đáng ngờ)</option>
                <option value="FALSE_POSITIVE">FALSE_POSITIVE (Cảnh báo giả)</option>
                <option value="ESCALATE">ESCALATE (Báo cáo cấp cao hơn)</option>
                <option value="INSUFFICIENT_EVIDENCE">INSUFFICIENT_EVIDENCE (Chưa đủ chứng cứ)</option>
              </select>
            </div>

            <div>
              <label
                htmlFor={rationaleTextareaId}
                style={{ display: "block", fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)", marginBottom: "3px" }}
              >
                Lý do đánh giá (Rationale) *:
              </label>
              <textarea
                id={rationaleTextareaId}
                rows={3}
                placeholder="Nhập nhận định điều tra chuyên môn..."
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                disabled={isMutating || isSubmittingFeedback}
                className="fc-input"
                style={{ width: "100%", resize: "vertical" }}
              />
            </div>

            {feedbackError && (
              <div style={{ color: "var(--fc-risk-high, #f43f5e)", fontSize: "11px" }}>{feedbackError}</div>
            )}
            {feedbackSuccess && (
              <div style={{ color: "var(--fc-risk-low, #10b981)", fontSize: "11px", fontWeight: 600 }}>
                Đã lưu phản hồi thành công!
              </div>
            )}

            <button
              type="submit"
              disabled={isMutating || isSubmittingFeedback || !analystId.trim()}
              className="fc-btn fc-btn-primary"
              style={{ padding: "8px 14px" }}
            >
              {isSubmittingFeedback ? "Đang gửi..." : "Gửi đánh giá vụ án"}
            </button>
          </form>

          <div
            className="fc-feedback-timeline"
            data-testid="feedback-history-list"
            style={{ marginTop: "14px" }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: "12px", color: "var(--fc-text-secondary, #cbd5e1)" }}>
                Lịch sử Phán quyết ({feedbackHistory.length})
              </strong>
            </div>

            {feedbackHistory.length === 0 ? (
              <div style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
                Chưa có phán quyết nào được ghi nhận cho hồ sơ này.
              </div>
            ) : (
              feedbackHistory.map((ev) => (
                <div key={ev.eventId} className="fc-feedback-item">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                    <span className={dispositionToneClass(ev.disposition)}>{ev.disposition}</span>
                    <span className="fc-status-pill">{ev.adjudicationStatus}</span>
                  </div>
                  <div style={{ fontSize: "12px", color: "var(--fc-text-primary, #f1f5f9)", lineHeight: 1.45 }}>
                    {ev.reason}
                  </div>
                  <div
                    className="fc-mono"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: "10px",
                      color: "var(--fc-text-muted, #94a3b8)",
                    }}
                  >
                    <span>ĐTV: {ev.analystId}</span>
                    <span>{formatEventTime(ev.createdAt)}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      <div hidden={!showSelection}>
        <details style={{ fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)", cursor: "pointer" }}>
          <summary><strong>Danh sách thực thể và giao dịch</strong></summary>
          <div style={{ marginTop: "6px", display: "flex", flexDirection: "column", gap: "4px" }}>
            <div><strong>Nút ({trace.nodes.length}):</strong></div>
            {trace.nodes.map((n) => (
              <div
                key={n.nodeId}
                onClick={() => onSelection({ kind: "node", id: n.nodeId })}
                style={{ cursor: "pointer", color: "var(--fc-accent, #38bdf8)" }}
              >
                • {n.accountHolderName ?? n.nodeId} ({n.entityType})
              </div>
            ))}
            <div style={{ marginTop: "6px" }}><strong>Giao dịch ({trace.edges.length}):</strong></div>
            {trace.edges.map((e) => (
              <div
                key={e.edgeId}
                onClick={() => onSelection({ kind: "edge", id: e.edgeId })}
                style={{ cursor: "pointer", color: "var(--fc-pin, #c084fc)" }}
              >
                • {e.edgeId}: {e.source} → {e.target}
              </div>
            ))}
          </div>
        </details>
      </div>
    </aside>
  );
};

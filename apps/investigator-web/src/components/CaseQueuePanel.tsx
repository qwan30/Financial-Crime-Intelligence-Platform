import React, { useId, useMemo } from "react";
import type { CaseQueueItemResponse } from "../api";
import { formatVndMillions } from "../canvas/model";

export type DispositionFilterValue =
  | "ALL"
  | "UNREVIEWED"
  | "CONFIRMED_SUSPICIOUS"
  | "ESCALATE"
  | "FALSE_POSITIVE"
  | "INSUFFICIENT_EVIDENCE";

export type CaseQueuePanelProps = {
  items: CaseQueueItemResponse[];
  total: number;
  isLoading: boolean;
  activeCaseId: string;
  searchQuery: string;
  dispositionFilter: DispositionFilterValue;
  onSearchChange: (query: string) => void;
  onDispositionChange: (disposition: DispositionFilterValue) => void;
  onSelectCase: (caseId: string) => void;
  onRefresh: () => void;
  onClose: () => void;
};

const FILTER_OPTIONS: ReadonlyArray<{
  value: DispositionFilterValue;
  label: string;
}> = [
  { value: "ALL", label: "Tất cả" },
  { value: "UNREVIEWED", label: "Chờ xử lý" },
  { value: "CONFIRMED_SUSPICIOUS", label: "Đáng ngờ" },
  { value: "ESCALATE", label: "Chuyển cấp" },
  { value: "FALSE_POSITIVE", label: "Cảnh báo giả" },
  { value: "INSUFFICIENT_EVIDENCE", label: "Thiếu chứng cứ" },
];

function formatFlowSummary(amount: number): string {
  if (!Number.isFinite(amount) || amount === 0) {
    return "0";
  }
  if (Math.abs(amount) >= 1_000_000) {
    return formatVndMillions(BigInt(Math.round(amount)));
  }
  return amount.toLocaleString("vi-VN");
}

function formatCreatedAt(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function dispositionBadgeClass(disposition: string | null): string {
  switch (disposition) {
    case "CONFIRMED_SUSPICIOUS":
      return "fc-status-pill tone-high";
    case "ESCALATE":
      return "fc-status-pill tone-med";
    case "FALSE_POSITIVE":
      return "fc-status-pill tone-low";
    case "INSUFFICIENT_EVIDENCE":
      return "fc-status-pill tone-accent";
    default:
      return "fc-status-pill";
  }
}

function riskFillColor(score: number): string {
  if (score >= 0.8) return "var(--fc-risk-high)";
  if (score >= 0.5) return "var(--fc-risk-med)";
  return "var(--fc-risk-low)";
}

export const CaseQueuePanel: React.FC<CaseQueuePanelProps> = ({
  items,
  total,
  isLoading,
  activeCaseId,
  searchQuery,
  dispositionFilter,
  onSearchChange,
  onDispositionChange,
  onSelectCase,
  onRefresh,
  onClose,
}) => {
  const captionId = useId();
  const searchInputId = useId();

  const kpis = useMemo(() => {
    const totalCases = Math.max(total, items.length);
    const unreviewed = items.filter((item) => !item.latestDisposition).length;
    const highRisk = items.filter((item) => (item.maxRiskScore ?? 0) >= 0.8).length;
    const pinned = items.filter((item) => item.pinCount > 0).length;
    return { totalCases, unreviewed, highRisk, pinned };
  }, [items, total]);

  const filteredItems = useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (dispositionFilter === "UNREVIEWED" && item.latestDisposition !== null) {
        return false;
      }
      if (
        dispositionFilter !== "ALL" &&
        dispositionFilter !== "UNREVIEWED" &&
        item.latestDisposition !== dispositionFilter
      ) {
        return false;
      }
      if (!normalizedQuery) {
        return true;
      }
      return (
        item.caseId.toLowerCase().includes(normalizedQuery) ||
        item.seedEntity.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [items, searchQuery, dispositionFilter]);

  const tableLabelVars = {
    "--label-2": '"Thực thể gốc"',
    "--label-3": '"Rủi ro tối đa"',
    "--label-4": '"Tổng dòng tiền"',
    "--label-5": '"Chứng cứ / Ghim"',
    "--label-6": '"Trạng thái xử lý"',
    "--label-7": '"Thời gian tạo"',
  } as React.CSSProperties;

  return (
    <section
      className="fc-queue-drawer"
      data-testid="case-queue-panel"
      aria-label="Hàng đợi Vụ án Điều tra"
    >
      <div className="fc-kpi-grid" data-testid="case-queue-kpis">
        <div className="fc-kpi-card">
          <span className="fc-kpi-label">Tổng vụ án</span>
          <span className="fc-kpi-value" data-testid="kpi-total-cases">
            {kpis.totalCases}
          </span>
        </div>
        <div className="fc-kpi-card">
          <span className="fc-kpi-label">Chờ xử lý</span>
          <span
            className="fc-kpi-value"
            style={{ color: "var(--fc-accent)" }}
            data-testid="kpi-unreviewed-cases"
          >
            {kpis.unreviewed}
          </span>
        </div>
        <div className="fc-kpi-card">
          <span className="fc-kpi-label">Rủi ro cao</span>
          <span
            className="fc-kpi-value"
            style={{ color: "var(--fc-risk-high)" }}
            data-testid="kpi-high-risk-cases"
          >
            {kpis.highRisk}
          </span>
        </div>
        <div className="fc-kpi-card">
          <span className="fc-kpi-label">Đã ghim SAR</span>
          <span
            className="fc-kpi-value"
            style={{ color: "var(--fc-pin)" }}
            data-testid="kpi-pinned-cases"
          >
            {kpis.pinned}
          </span>
        </div>
      </div>

      <div className="fc-queue-controls">
        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          <label htmlFor={searchInputId} className="fc-sr-only">
            Tìm kiếm vụ án
          </label>
          <input
            id={searchInputId}
            type="search"
            className="fc-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Lọc mã vụ án hoặc thực thể gốc..."
            aria-label="Tìm kiếm hàng đợi vụ án"
            data-testid="case-queue-search"
            style={{ minInlineSize: "240px" }}
          />
          <div className="fc-pill-group" role="group" aria-label="Bộ lọc kết luận xử lý">
            {FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className="fc-filter-pill"
                aria-pressed={dispositionFilter === opt.value}
                onClick={() => onDispositionChange(opt.value)}
                data-testid={`queue-filter-${opt.value}`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <button
            type="button"
            className="fc-btn"
            onClick={onRefresh}
            disabled={isLoading}
          >
            {isLoading ? "Đang đồng bộ..." : "Làm mới"}
          </button>
          <button
            type="button"
            className="fc-btn"
            onClick={onClose}
            aria-label="Thu gọn hàng đợi vụ án"
          >
            Đóng hàng đợi
          </button>
        </div>
      </div>

      <div
        tabIndex={0}
        role="region"
        aria-labelledby={captionId}
        className="fc-table-wrapper"
        data-testid="case-queue-table-region"
      >
        <table className="fc-queue-table" style={tableLabelVars}>
          <caption id={captionId} className="fc-sr-only">
            Danh sách hồ sơ vụ án điều tra tội phạm tài chính
          </caption>
          <thead>
            <tr>
              <th scope="col">Mã vụ án</th>
              <th scope="col">Thực thể gốc</th>
              <th scope="col">Rủi ro tối đa</th>
              <th scope="col">Tổng dòng tiền</th>
              <th scope="col">Chứng cứ / Ghim</th>
              <th scope="col">Trạng thái xử lý</th>
              <th scope="col">Thời gian tạo</th>
            </tr>
          </thead>
          <tbody>
            {filteredItems.length === 0 ? (
              <tr>
                <td
                  colSpan={7}
                  style={{
                    textAlign: "center",
                    padding: "20px",
                    color: "var(--fc-text-muted)",
                    cursor: "default",
                  }}
                >
                  {isLoading
                    ? "Đang tải danh sách vụ án..."
                    : "Không có hồ sơ vụ án khớp bộ lọc hiện tại."}
                </td>
              </tr>
            ) : (
              filteredItems.map((item) => {
                const isActive = item.caseId === activeCaseId;
                const score = item.maxRiskScore;
                return (
                  <tr
                    key={item.caseId}
                    className={isActive ? "is-active-row" : undefined}
                    data-testid={`case-queue-row-${item.caseId}`}
                    onClick={() => onSelectCase(item.caseId)}
                  >
                    <th scope="row">
                      <button
                        type="button"
                        className="fc-row-link"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectCase(item.caseId);
                        }}
                      >
                        {item.caseId}
                      </button>
                    </th>
                    <td className="fc-mono">{item.seedEntity}</td>
                    <td>
                      {score !== null && score !== undefined ? (
                        <span className="fc-risk-meter">
                          <span className="fc-risk-track" aria-hidden="true">
                            <span
                              className="fc-risk-fill"
                              style={{
                                inlineSize: `${Math.max(4, Math.min(100, Math.round(score * 100)))}%`,
                                backgroundColor: riskFillColor(score),
                              }}
                            />
                          </span>
                          <span className="fc-mono">{score.toFixed(2)}</span>
                        </span>
                      ) : (
                        <span className="fc-mono" style={{ color: "var(--fc-text-muted)" }}>
                          N/A
                        </span>
                      )}
                    </td>
                    <td className="fc-mono">{formatFlowSummary(item.totalFlowAmount)}</td>
                    <td className="fc-mono">
                      {item.evidenceCount} EV · {item.pinCount} SAR
                    </td>
                    <td>
                      <span className={dispositionBadgeClass(item.latestDisposition)}>
                        {item.latestDisposition ?? "UNREVIEWED"}
                      </span>
                    </td>
                    <td className="fc-mono">{formatCreatedAt(item.createdAt)}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
};

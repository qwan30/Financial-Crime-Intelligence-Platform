import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  fetchSarReport,
  SarReportResponse,
  WorkbenchData,
} from "../api";

export type SarReportModalProps = {
  isOpen: boolean;
  workbenchData: WorkbenchData | null;
  latestDisposition?: string | null;
  onClose: () => void;
};

export function buildFallbackSarReport(
  wb: WorkbenchData,
  latestDisposition: string | null = null
): SarReportResponse {
  const supporting = wb.evidence.filter((e) => e.polarity === "SUPPORTING");
  const mitigating = wb.evidence.filter((e) => e.polarity === "MITIGATING");
  const pins = wb.pins ?? [];
  const totalPinnedAmount = pins.reduce(
    (sum, p) => sum + (Number.isFinite(p.transaction.flowAmount) ? p.transaction.flowAmount : 0),
    0
  );
  const generatedAt = new Date().toISOString();

  const lines: string[] = [
    `# HỒ SƠ BÁO CÁO GIAO DỊCH ĐÁNG NGỜ (SAR / STR): ${wb.case.caseId}`,
    ``,
    `- **Mã vụ án**: \`${wb.case.caseId}\``,
    `- **Thực thể hạt giống**: \`${wb.case.seedEntity}\``,
    `- **Snapshot Hash (SHA-256)**: \`${wb.case.snapshotHash}\``,
    `- **Thời điểm trích xuất**: \`${generatedAt}\``,
    `- **Kết luận hiện tại**: \`${latestDisposition ?? "UNREVIEWED"}\``,
    ``,
    `## 1. Giao dịch Đã Ghim vào Hồ sơ SAR (${pins.length})`,
  ];

  if (pins.length === 0) {
    lines.push(`- Chưa có giao dịch nào được ghim trực tiếp.`);
  } else {
    for (const p of pins) {
      const currency = p.transaction.currency ?? "VND";
      const tag = p.typologyTag ? ` [${p.typologyTag}]` : "";
      lines.push(
        `- \`${p.edgeId}\`${tag}: \`${p.transaction.source}\` -> \`${p.transaction.target}\` | **${p.transaction.flowAmount.toLocaleString("en-US")} ${currency}** (ĐTV: \`${p.analystId}\`)`
      );
    }
  }

  lines.push(
    ``,
    `## 2. Chứng cứ Định danh & Dòng tiền (${supporting.length} buộc tội / ${mitigating.length} giảm nhẹ)`
  );
  if (wb.evidence.length === 0) {
    lines.push(`- Chưa ghi nhận mục chứng cứ độc lập.`);
  } else {
    for (const ev of wb.evidence) {
      lines.push(
        `- [\`${ev.polarity}\`] \`${ev.evidenceId}\` (${ev.category}): ${ev.payloadSummary} — Hash: \`${ev.integrityHash.slice(0, 16)}...\``
      );
    }
  }

  lines.push(
    ``,
    `## 3. Nhận định AI Copilot (\`${wb.hypothesis.status}\`)`,
    `${wb.hypothesis.summary}`
  );
  if (wb.hypothesis.claims.length > 0) {
    lines.push(``);
    for (const claim of wb.hypothesis.claims) {
      const cites = claim.citedEvidenceIds.map((id) => `\`${id}\``).join(", ");
      lines.push(`- ${claim.claimText}${cites ? ` ( Dẫn chứng: ${cites} )` : ""}`);
    }
  }

  return {
    caseId: wb.case.caseId,
    generatedAt,
    seedEntity: wb.case.seedEntity,
    snapshotHash: wb.case.snapshotHash,
    pinCount: pins.length,
    totalPinnedAmount,
    supportingEvidenceCount: supporting.length,
    mitigatingEvidenceCount: mitigating.length,
    latestDisposition,
    hypothesisStatus: wb.hypothesis.status,
    hypothesisSummary: wb.hypothesis.summary,
    markdownReport: lines.join("\n"),
  };
}

export const SarReportModal: React.FC<SarReportModalProps> = ({
  isOpen,
  workbenchData,
  latestDisposition = null,
  onClose,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [serverReport, setServerReport] = useState<SarReportResponse | null>(null);
  const [isFetching, setIsFetching] = useState(false);
  const [copied, setCopied] = useState(false);

  const fallbackReport = useMemo(() => {
    if (!isOpen || !workbenchData) return null;
    return buildFallbackSarReport(workbenchData, latestDisposition);
  }, [isOpen, workbenchData, latestDisposition]);

  const activeReport = isOpen ? (serverReport ?? fallbackReport) : null;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen || !workbenchData) {
      setServerReport(null);
      setCopied(false);
      return;
    }

    const controller = new AbortController();
    setIsFetching(true);

    fetchSarReport(workbenchData.case.caseId, "", controller.signal)
      .then((res) => {
        if (
          !controller.signal.aborted &&
          res.success &&
          res.data &&
          typeof res.data.markdownReport === "string"
        ) {
          setServerReport(res.data);
        }
      })
      .catch(() => {
        return;
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsFetching(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [isOpen, workbenchData]);

  const handleNativeClose = () => {
    if (dialogRef.current) {
      dialogRef.current.returnValue = "";
    }
    onClose();
  };

  const handleCopy = async () => {
    if (!activeReport) return;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(activeReport.markdownReport);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };

  const handleDownload = () => {
    if (!activeReport) return;
    const blob = new Blob([activeReport.markdownReport], {
      type: "text/markdown;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `SAR_${activeReport.caseId}.md`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="fc-dialog"
      data-testid="sar-report-modal"
      onClose={handleNativeClose}
    >
      <div className="fc-dialog-header">
        <div>
          <h2
            id={titleId}
            style={{ margin: 0, fontSize: "15px", fontWeight: 700, color: "var(--fc-text-primary)" }}
          >
            Hồ sơ Báo cáo Giao dịch Đáng ngờ (SAR / STR)
          </h2>
          {isOpen && activeReport && (
            <div
              className="fc-mono"
              style={{ fontSize: "11px", color: "var(--fc-text-muted)", marginTop: "3px" }}
            >
              Mã hồ sơ: {activeReport.caseId} · Snapshot: {activeReport.snapshotHash.slice(0, 16)}...
            </div>
          )}
        </div>
        {isOpen && (
          <span className={serverReport ? "fc-status-pill tone-low" : "fc-status-pill tone-accent"}>
            {isFetching
              ? "Đang đồng bộ máy chủ..."
              : serverReport
              ? "Bản chính thức (API)"
              : "Bản tổng hợp cục bộ"}
          </span>
        )}
      </div>

      {isOpen && activeReport && (
        <>
          <div className="fc-dialog-body">
            <div className="fc-kpi-grid" data-testid="sar-kpi-summary">
              <div className="fc-kpi-card">
                <span className="fc-kpi-label">Giao dịch ghim SAR</span>
                <span className="fc-kpi-value" style={{ color: "var(--fc-pin)" }}>
                  {activeReport.pinCount}
                </span>
              </div>
              <div className="fc-kpi-card">
                <span className="fc-kpi-label">Tổng giá trị ghim</span>
                <span className="fc-kpi-value">
                  {activeReport.totalPinnedAmount.toLocaleString("vi-VN")}
                </span>
              </div>
              <div className="fc-kpi-card">
                <span className="fc-kpi-label">Chứng cứ buộc tội</span>
                <span className="fc-kpi-value" style={{ color: "var(--fc-risk-low)" }}>
                  {activeReport.supportingEvidenceCount}
                </span>
              </div>
              <div className="fc-kpi-card">
                <span className="fc-kpi-label">Chứng cứ giảm nhẹ</span>
                <span className="fc-kpi-value" style={{ color: "var(--fc-accent)" }}>
                  {activeReport.mitigatingEvidenceCount}
                </span>
              </div>
            </div>

            <pre className="fc-sar-preview" data-testid="sar-markdown-preview">
              <code>{activeReport.markdownReport}</code>
            </pre>
          </div>

          <div className="fc-dialog-footer">
            <button
              type="button"
              className="fc-btn"
              data-testid="copy-sar-markdown"
              onClick={handleCopy}
            >
              {copied ? "Đã sao chép!" : "Sao chép Markdown"}
            </button>
            <button
              type="button"
              className="fc-btn fc-btn-primary"
              data-testid="download-sar-markdown"
              onClick={handleDownload}
            >
              Tải xuống .md
            </button>
            <form
              method="dialog"
              onSubmit={(e) => {
                e.preventDefault();
                dialogRef.current?.close("close");
              }}
            >
              <button type="submit" value="close" className="fc-btn" autoFocus>
                Đóng
              </button>
            </form>
          </div>
        </>
      )}
    </dialog>
  );
};

import React, { useCallback, useEffect, useId, useMemo } from "react";
import { formatVndMillions, LayoutName, ViewState } from "./model";

export type PlaybackSpeed = 1 | 2 | 4;

export type CanvasControlsProps = {
  view: ViewState;
  timeMin: number | null;
  timeMax: number | null;
  playing: boolean;
  speed: PlaybackSpeed;
  expanding: boolean;
  canExpand: boolean;
  hiddenCount: number;
  totalLoadedEdges: number;
  isTruncated: boolean;
  unknownTimeCount: number;
  onLayout: (layout: LayoutName) => void;
  onAmount: (amountVnd: number) => void;
  onCutoff: (cutoffMs: number) => void;
  onPlay: () => void;
  onSpeed: (speed: PlaybackSpeed) => void;
  onFit: () => void;
  onExpand: () => void;
  onRestoreHidden: () => void;
  onTogglePinSelected?: () => void;
  onHideSelected?: () => void;
  onClearSelection?: () => void;
};

export const CanvasControls: React.FC<CanvasControlsProps> = ({
  view,
  timeMin,
  timeMax,
  playing,
  speed,
  expanding,
  canExpand,
  hiddenCount,
  totalLoadedEdges,
  isTruncated,
  unknownTimeCount,
  onLayout,
  onAmount,
  onCutoff,
  onPlay,
  onSpeed,
  onFit,
  onExpand,
  onRestoreHidden,
  onTogglePinSelected,
  onHideSelected,
  onClearSelection,
}) => {
  const thresholdInputId = useId();
  const timelineInputId = useId();

  const handleKeyDown = useCallback(
    (event: KeyboardEvent) => {
      if (typeof document !== "undefined" && document.querySelector("dialog[open]")) {
        return;
      }

      const element = event.target instanceof Element ? event.target : null;
      const editing = element?.closest(
        "input,textarea,select,[contenteditable='true'],[role='textbox']"
      );
      if (editing || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) {
        return;
      }

      if (event.code === "Space") {
        event.preventDefault();
        onPlay();
      } else if (event.key === "f" || event.key === "F") {
        event.preventDefault();
        onFit();
      } else if (event.key === "p" || event.key === "P") {
        event.preventDefault();
        onTogglePinSelected?.();
      } else if (event.key === "1") {
        event.preventDefault();
        onLayout("causal");
      } else if (event.key === "2") {
        event.preventDefault();
        onLayout("cose");
      } else if (event.key === "3") {
        event.preventDefault();
        onLayout("concentric");
      } else if (event.key === "Delete" || event.key === "Backspace") {
        event.preventDefault();
        onHideSelected?.();
      } else if (event.key === "Escape") {
        event.preventDefault();
        onClearSelection?.();
      }
    },
    [
      onPlay,
      onFit,
      onTogglePinSelected,
      onLayout,
      onHideSelected,
      onClearSelection,
    ]
  );

  useEffect(() => {
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  const formattedTime = useMemo(() => {
    if (view.cutoffMs === null) return "Chưa có dữ liệu thời gian";
    const d = new Date(view.cutoffMs);
    return isNaN(d.getTime())
      ? "Thời gian không hợp lệ"
      : d.toLocaleString("vi-VN", {
          timeZone: "Asia/Ho_Chi_Minh",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
        });
  }, [view.cutoffMs]);

  const timelinePercent = useMemo(() => {
    if (timeMin === null || timeMax === null || timeMin >= timeMax || view.cutoffMs === null) {
      return 100;
    }
    const ratio = (view.cutoffMs - timeMin) / (timeMax - timeMin);
    return Math.max(0, Math.min(100, Math.round(ratio * 100)));
  }, [timeMin, timeMax, view.cutoffMs]);

  const thresholdLabel = formatVndMillions(BigInt(view.amountThresholdVnd));

  return (
    <>
      <div
        className="canvas-toolbar"
        data-testid="canvas-toolbar"
        style={{
          position: "absolute",
          top: "14px",
          left: "14px",
          zIndex: 10,
          display: "flex",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "8px",
          background: "var(--fc-bg-panel, #0b111e)",
          border: "1px solid var(--fc-border-strong, #334868)",
          borderRadius: "var(--fc-radius-md, 6px)",
          padding: "6px 12px",
          boxShadow: "0 6px 20px rgba(0, 0, 0, 0.55)",
          color: "var(--fc-text-primary, #f1f5f9)",
          fontSize: "12px",
        }}
      >
        <div
          style={{
            display: "flex",
            gap: "2px",
            background: "var(--fc-bg-root, #060911)",
            border: "1px solid var(--fc-border, #1e2d45)",
            borderRadius: "var(--fc-radius-sm, 4px)",
            padding: "2px",
          }}
        >
          {(
            [
              { key: "causal", label: "Causal (1)", title: "Bố cục Nguyên nhân (Phím 1)" },
              { key: "cose", label: "CoSE (2)", title: "Bố cục CoSE (Phím 2)" },
              { key: "concentric", label: "Concentric (3)", title: "Bố cục Đồng tâm (Phím 3)" },
            ] as const
          ).map((item) => {
            const active = view.layout === item.key;
            return (
              <button
                key={item.key}
                type="button"
                className="canvas-btn"
                style={{
                  background: active ? "var(--fc-action-bg, #0284c7)" : "transparent",
                  color: active ? "#ffffff" : "var(--fc-text-secondary, #cbd5e1)",
                  border: "none",
                  borderRadius: "var(--fc-radius-xs, 3px)",
                  padding: "4px 9px",
                  minBlockSize: "26px",
                  cursor: "pointer",
                  fontSize: "12px",
                  fontWeight: 600,
                }}
                onClick={() => onLayout(item.key)}
                aria-pressed={active}
                title={item.title}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            borderLeft: "1px solid var(--fc-border, #1e2d45)",
            paddingLeft: "10px",
          }}
        >
          <label
            htmlFor={thresholdInputId}
            style={{ color: "var(--fc-text-muted, #94a3b8)", fontSize: "12px", whiteSpace: "nowrap" }}
          >
            Ngưỡng (VND):
          </label>
          <input
            id={thresholdInputId}
            type="range"
            min={0}
            max={100_000_000}
            step={1_000_000}
            value={view.amountThresholdVnd}
            onChange={(e) => onAmount(Number(e.target.value))}
            aria-valuetext={thresholdLabel}
            style={{ width: "96px", cursor: "pointer", accentColor: "var(--fc-accent, #38bdf8)" }}
          />
          <span
            className="fc-mono"
            style={{
              minWidth: "56px",
              fontSize: "12px",
              color: "var(--fc-accent, #38bdf8)",
            }}
          >
            {thresholdLabel}
          </span>
        </div>

        <button
          type="button"
          className="fc-btn canvas-btn"
          onClick={onFit}
          title="Phóng vừa khung hình (F)"
        >
          Phóng vừa (F)
        </button>

        <button
          type="button"
          className="fc-btn canvas-btn"
          disabled={!canExpand || expanding}
          onClick={onExpand}
          title="Mở rộng Hop tiếp theo"
        >
          {expanding ? "Đang mở rộng..." : "Mở rộng Hop"}
        </button>

        {hiddenCount > 0 && (
          <button
            type="button"
            className="fc-btn fc-btn-primary canvas-btn"
            onClick={onRestoreHidden}
          >
            Khôi phục ({hiddenCount})
          </button>
        )}

        <div
          className="fc-tabular"
          style={{
            display: "flex",
            gap: "8px",
            borderLeft: "1px solid var(--fc-border, #1e2d45)",
            paddingLeft: "10px",
            color: "var(--fc-text-muted, #94a3b8)",
            fontSize: "11px",
          }}
        >
          <span>{totalLoadedEdges} giao dịch</span>
          {isTruncated && (
            <span style={{ color: "var(--fc-risk-med, #f59e0b)", fontWeight: 600 }}>
              Giới hạn 100 giao dịch
            </span>
          )}
          {unknownTimeCount > 0 && (
            <span style={{ color: "var(--fc-risk-med, #f59e0b)" }}>
              {unknownTimeCount} không rõ thời gian
            </span>
          )}
        </div>

        <details style={{ cursor: "pointer", fontSize: "11px", color: "var(--fc-text-muted, #94a3b8)" }}>
          <summary>Phím tắt</summary>
          <div
            style={{
              position: "absolute",
              top: "100%",
              left: 0,
              marginTop: "6px",
              background: "var(--fc-bg-panel, #0b111e)",
              border: "1px solid var(--fc-border-strong, #334868)",
              borderRadius: "var(--fc-radius-md, 6px)",
              padding: "8px 12px",
              width: "248px",
              color: "var(--fc-text-secondary, #cbd5e1)",
              boxShadow: "0 8px 20px rgba(0, 0, 0, 0.6)",
            }}
          >
            <div><strong>Space:</strong> Phát / Tạm dừng</div>
            <div><strong>F:</strong> Phóng vừa</div>
            <div><strong>P:</strong> Ghim / Bỏ ghim SAR giao dịch</div>
            <div><strong>1, 2, 3:</strong> Chuyển bố cục</div>
            <div><strong>Del / Backspace:</strong> Ẩn nhánh</div>
            <div><strong>Esc:</strong> Bỏ chọn / Bỏ tiêu điểm</div>
          </div>
        </details>
      </div>

      <div
        className="canvas-timeline"
        data-testid="canvas-timeline"
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          width: "100%",
          height: "60px",
          background: "var(--fc-bg-panel, #0b111e)",
          borderTop: "1px solid var(--fc-border, #1e2d45)",
          boxSizing: "border-box",
          padding: "0 18px",
          display: "flex",
          alignItems: "center",
          gap: "14px",
          zIndex: 10,
          color: "var(--fc-text-primary, #f1f5f9)",
        }}
      >
        <button
          type="button"
          onClick={onPlay}
          aria-label={playing ? "Tạm dừng phát dòng tiền" : "Phát lại dòng tiền"}
          className="fc-btn fc-btn-primary"
          style={{
            width: "34px",
            height: "34px",
            padding: 0,
            fontSize: "14px",
          }}
        >
          {playing ? "⏸" : "▶"}
        </button>

        <div
          style={{
            display: "flex",
            gap: "2px",
            background: "var(--fc-bg-root, #060911)",
            border: "1px solid var(--fc-border, #1e2d45)",
            borderRadius: "var(--fc-radius-sm, 4px)",
            padding: "2px",
          }}
        >
          {([1, 2, 4] as const).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onSpeed(s)}
              aria-pressed={speed === s}
              className="fc-tabular"
              style={{
                background: speed === s ? "var(--fc-action-bg, #0284c7)" : "transparent",
                color: speed === s ? "#ffffff" : "var(--fc-text-secondary, #cbd5e1)",
                border: "none",
                borderRadius: "var(--fc-radius-xs, 3px)",
                padding: "3px 8px",
                minBlockSize: "24px",
                fontSize: "11px",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {s}.0x
            </button>
          ))}
        </div>

        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: "3px" }}>
          <div
            className="fc-mono"
            style={{
              display: "flex",
              justifyContent: "space-between",
              fontSize: "11px",
              color: "var(--fc-text-muted, #94a3b8)",
            }}
          >
            <span>{formattedTime}</span>
            <span>{timelinePercent}%</span>
          </div>
          <input
            id={timelineInputId}
            type="range"
            min={timeMin ?? 0}
            max={timeMax ?? 100}
            step={1}
            disabled={timeMin === null || timeMax === null || timeMin >= timeMax}
            value={view.cutoffMs ?? timeMin ?? 0}
            onChange={(e) => onCutoff(Number(e.target.value))}
            aria-valuetext={`${formattedTime} (${timelinePercent}%)`}
            style={{
              width: "100%",
              cursor: "pointer",
              height: "6px",
              accentColor: "var(--fc-accent, #38bdf8)",
            }}
          />
        </div>
      </div>
    </>
  );
};

import React, { useEffect, useId, useRef, useState } from "react";
import {
  clearSessionAuth,
  getSessionAuth,
  SessionAuth,
  setSessionAuth,
} from "../api";

export type SessionModalProps = {
  isOpen: boolean;
  onSave: (auth: SessionAuth) => void;
  onClose: () => void;
};

export const SessionModal: React.FC<SessionModalProps> = ({
  isOpen,
  onSave,
  onClose,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const analystFieldId = useId();
  const tokenFieldId = useId();

  const [analystId, setAnalystId] = useState("");
  const [apiToken, setApiToken] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen) {
      const current = getSessionAuth();
      setAnalystId(current.analystId);
      setApiToken(current.apiToken);
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  const handleNativeClose = () => {
    if (dialogRef.current) {
      dialogRef.current.returnValue = "";
    }
    onClose();
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const updated = setSessionAuth({ analystId, apiToken });
    onSave(updated);
    dialogRef.current?.close("save");
  };

  const handleClear = () => {
    const cleared = clearSessionAuth();
    setAnalystId(cleared.analystId);
    setApiToken(cleared.apiToken);
    onSave(cleared);
    dialogRef.current?.close("clear");
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="fc-dialog fc-session-dialog"
      data-testid="session-modal"
      onClose={handleNativeClose}
    >
      <div className="fc-dialog-header">
        <h2
          id={titleId}
          style={{ margin: 0, fontSize: "15px", fontWeight: 700, color: "var(--fc-text-primary)" }}
        >
          Phiên Điều tra & Xác thực API
        </h2>
        <span className="fc-status-pill tone-accent">Session Scope</span>
      </div>

      {isOpen && (
        <form onSubmit={handleSubmit}>
          <div className="fc-dialog-body">
            <p
              style={{
                margin: 0,
                fontSize: "12px",
                lineHeight: 1.5,
                color: "var(--fc-text-secondary)",
              }}
            >
              Thông tin phiên được lưu cục bộ trong <code>sessionStorage</code> của thẻ trình duyệt hiện tại và tự động đính kèm vào mọi yêu cầu Case API.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              <label
                htmlFor={analystFieldId}
                style={{ fontSize: "12px", fontWeight: 600, color: "var(--fc-text-secondary)" }}
              >
                Định danh phiên làm việc (Default Analyst)
              </label>
              <input
                id={analystFieldId}
                type="text"
                className="fc-input"
                value={analystId}
                onChange={(e) => setAnalystId(e.target.value)}
                placeholder="VD: investigator_vn"
                data-testid="session-analyst-input"
                autoFocus
              />
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              <label
                htmlFor={tokenFieldId}
                style={{ fontSize: "12px", fontWeight: 600, color: "var(--fc-text-secondary)" }}
              >
                Bearer Token xác thực (Case API)
              </label>
              <input
                id={tokenFieldId}
                type="password"
                className="fc-input fc-mono"
                value={apiToken}
                onChange={(e) => setApiToken(e.target.value)}
                placeholder="Nhập khóa Bearer Token..."
                data-testid="session-token-input"
                autoComplete="off"
              />
            </div>
          </div>

          <div className="fc-dialog-footer">
            <button
              type="button"
              className="fc-btn"
              data-testid="clear-session-btn"
              onClick={handleClear}
            >
              Xóa phiên
            </button>
            <button
              type="button"
              className="fc-btn"
              onClick={() => dialogRef.current?.close("cancel")}
            >
              Hủy
            </button>
            <button
              type="submit"
              className="fc-btn fc-btn-primary"
              data-testid="save-session-btn"
            >
              Lưu phiên làm việc
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
};

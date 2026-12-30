import type { CaseSummary } from "../types";
import { Button } from "./ui";

interface CaseQueueProps {
  cases: CaseSummary[];
  selectedId: string;
  query: string;
  disposition: string;
  loading: boolean;
  onQueryChange: (value: string) => void;
  onDispositionChange: (value: string) => void;
  onRefresh: () => void;
  onSelect: (caseId: string) => void;
}

const money = (value: number | undefined) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(value ?? 0);

export function CaseQueue(props: CaseQueueProps) {
  return (
    <section id="case-queue" className="queue-panel" aria-label="Case queue">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Assigned work</p>
          <h2>Case queue</h2>
        </div>
        <Button variant="secondary" type="button" onClick={props.onRefresh} disabled={props.loading}>
          {props.loading ? "Loading…" : "Refresh"}
        </Button>
      </div>
      <label className="field-label" htmlFor="case-search">Search case or seed entity</label>
      <input id="case-search" className="field-input" type="search" value={props.query} onChange={(event) => props.onQueryChange(event.target.value)} placeholder="e.g. case-001" />
      <label className="field-label" htmlFor="disposition-filter">Review status</label>
      <select id="disposition-filter" className="field-input" value={props.disposition} onChange={(event) => props.onDispositionChange(event.target.value)}>
        <option value="ALL">All statuses</option>
        <option value="UNREVIEWED">Unreviewed</option>
        <option value="ESCALATE">Escalate</option>
        <option value="CLEAR">Clear</option>
        <option value="MONITOR">Monitor</option>
      </select>
      <p className="queue-count">{props.cases.length} case{props.cases.length === 1 ? "" : "s"} shown</p>
      <div className="queue-list" aria-live="polite">
        {props.cases.length === 0 ? <div className="empty-state">No assigned cases match this filter.</div> : props.cases.map((item) => (
          <button className={`case-row ${item.caseId === props.selectedId ? "active" : ""}`} aria-current={item.caseId === props.selectedId ? "true" : undefined} type="button" key={item.caseId} onClick={() => props.onSelect(item.caseId)}>
            <span className="case-row-top"><strong>{item.caseId}</strong><span className={`badge ${String(item.latestDisposition ?? "UNREVIEWED").toLowerCase()}`}>{item.latestDisposition ?? "UNREVIEWED"}</span></span>
            <span>Seed {item.seedEntity} · {item.traceEdgeCount ?? 0} trace edges</span>
            <span>{money(item.totalFlowAmount)} posted flow · {item.evidenceCount ?? 0} evidence items</span>
          </button>
        ))}
      </div>
    </section>
  );
}

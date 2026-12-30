import { useState } from "react";
import type { DiscoveryResponse, FeedbackItem, Hypothesis, TraceEdge, TraceNode, Transaction, WorkbenchResponse } from "../types";

interface WorkbenchProps {
  workbench: WorkbenchResponse;
  discovery: DiscoveryResponse | null;
  feedback: FeedbackItem[];
  graph: { nodes: TraceNode[]; edges: TraceEdge[] };
  selectedEdges: string[];
  pinEdgeId: string;
  typology: string;
  disposition: string;
  reason: string;
  sar: string;
  busyAction: string;
  liveUpdates: boolean;
  onLiveToggle: () => void;
  onExpandGraph: (nodeId: string) => void;
  onSelectEdge: (edgeId: string, checked: boolean) => void;
  onPinEdgeChange: (value: string) => void;
  onTypologyChange: (value: string) => void;
  onCalculate: () => void;
  onPin: () => void;
  onDispositionChange: (value: string) => void;
  onReasonChange: (value: string) => void;
  onFeedback: (status: "PENDING" | "ACCEPTED") => void;
  onLoadSar: () => void;
}

const money = (value: number | undefined) => new Intl.NumberFormat("en-US", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(value ?? 0);
const text = (value: string | undefined, fallback: string) => value || fallback;

function Evidence({ items }: { items: WorkbenchResponse["evidence"] }) {
  return <div className="stack">{items?.length ? items.map((item, index) => <article className="evidence-row" key={`${item.category}-${index}`}><strong>{text(item.category, "Evidence")}</strong><span>{text(item.sourceReference, "Source unavailable")}</span><p>{text(item.payloadSummary, "No summary supplied")}</p></article>) : <div className="empty-state">No evidence is attached to this snapshot.</div>}</div>;
}

function Hypothesis({ value }: { value?: Hypothesis }) {
  const claims = value?.claims ?? [];
  return <section className="card"><div className="section-heading"><div><p className="eyebrow">Analyst assist</p><h2>Evidence hypothesis</h2></div><span className="badge warning">{(value?.status ?? "AI_UNAVAILABLE").replaceAll("_", " ")}</span></div><p className="hypothesis">{text(value?.summary, "Generate an advisory summary after reviewing the evidence. It never replaces analyst judgment.")}</p>{claims.length ? <ul className="claim-list">{claims.map((claim, index) => <li key={index}>{claim.statement ?? claim.claim ?? claim.text}</li>)}</ul> : null}</section>;
}

function GraphVisual({ nodes, edges, onExpand }: { nodes: TraceNode[]; edges: TraceEdge[]; onExpand: (nodeId: string) => void }) {
  const width = 640;
  const height = 250;
  const columns = Math.min(4, Math.max(1, nodes.length));
  const positions = new Map(nodes.map((node, index) => [node.nodeId, { x: (width / (columns + 1)) * ((index % columns) + 1), y: 48 + Math.floor(index / columns) * 78 }]));
  return <div className="graph-visualization"><svg className="graph-svg" viewBox={`0 0 ${width} ${height}`} role="group" aria-label="Interactive transaction graph">{edges.map((edge) => { const source = positions.get(edge.source); const target = positions.get(edge.target); return source && target ? <line key={edge.edgeId} x1={source.x} y1={source.y} x2={target.x} y2={target.y} aria-hidden="true" /> : null; })}{nodes.map((node) => { const point = positions.get(node.nodeId); if (!point) return null; const expand = () => onExpand(node.nodeId); return <g className={`graph-svg-node ${node.isSeed ? "seed" : ""}`} key={node.nodeId} tabIndex={0} role="button" aria-label={`Expand ${node.nodeId}`} onClick={expand} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); expand(); } }}><circle cx={point.x} cy={point.y} r="25" /><text x={point.x} y={point.y + 4}>{node.nodeId.slice(0, 12)}…</text></g>; })}</svg></div>;
}

function Graph({ nodes, edges, onExpand }: { nodes: TraceNode[]; edges: TraceEdge[]; onExpand: (nodeId: string) => void }) {
  return <section className="card"><div className="section-heading"><div><p className="eyebrow">Trace map</p><h2>Transaction graph</h2></div><span className="badge neutral">{nodes.length} nodes · {edges.length} edges</span></div><p className="muted">Select a node to expand its authorized neighbors within the current snapshot.</p><div className="graph-layout"><div className="graph-stack"><GraphVisual nodes={nodes} edges={edges} onExpand={onExpand} /><div className="graph-canvas" role="group" aria-label="Transaction graph nodes">{nodes.length ? nodes.map((node) => <button className={`graph-node ${node.isSeed ? "seed" : ""}`} type="button" key={node.nodeId} onClick={() => onExpand(node.nodeId)}><strong>{node.nodeId}</strong><span>{text(node.entityType, "entity")}{node.riskScore == null ? "" : ` · risk ${node.riskScore.toFixed(2)}`}</span><span>{node.isSeed ? "Seed node · click to expand" : "Click to expand neighbors"}</span></button>) : <div className="empty-state">No graph nodes are available for this snapshot.</div>}</div></div><div className="graph-edges">{edges.length ? edges.map((edge) => <article className="graph-edge" key={edge.edgeId}><strong>{edge.source} → {edge.target}</strong><span>{money(edge.flowAmount)} · {text(edge.relationshipType, "trace edge")}</span></article>) : <div className="empty-state">No visible edges.</div>}</div></div></section>;
}

function Transactions({ items }: { items?: Transaction[] }) {
  return <div className="transactions">{items?.length ? items.map((item) => <article className="transaction-row" key={item.id}><span>{item.id}</span><span>{item.source} → {item.target}</span><strong>{money(item.amountVnd ?? item.amount_vnd)}</strong><span className="badge neutral">{item.status ?? "unknown"}</span></article>) : <div className="empty-state">No transactions were discovered for this query.</div>}</div>;
}

export function Workbench(props: WorkbenchProps) {
  const expectedEdges = props.workbench.case.traceEdgeIds?.length ?? props.graph.edges.length;
  const [activeStep, setActiveStep] = useState("evidence-section");
  return <div className="workbench-content">
    <div className="page-heading"><div><p className="eyebrow">Investigation snapshot</p><h1>{props.workbench.case.caseId}</h1><p className="snapshot">Seed <code>{props.workbench.case.seedEntity}</code> · Snapshot <code>{props.workbench.case.snapshotHash.slice(0, 12)}…</code></p></div><div className="page-actions"><button className="button secondary" type="button" onClick={props.onLoadSar}>Open SAR draft</button><button className="button secondary" type="button" aria-pressed={props.liveUpdates} onClick={props.onLiveToggle}>{props.liveUpdates ? "Live updates: On" : "Live updates: Off"}</button></div></div>
    <nav className="workflow-nav" aria-label="Investigation workflow"><a href="#evidence-section" aria-current={activeStep === "evidence-section" ? "step" : undefined} onClick={() => setActiveStep("evidence-section")}>1 · Explore evidence</a><a href="#attribution-section" aria-current={activeStep === "attribution-section" ? "step" : undefined} onClick={() => setActiveStep("attribution-section")}>2 · Assess attribution</a><a href="#review-section" aria-current={activeStep === "review-section" ? "step" : undefined} onClick={() => setActiveStep("review-section")}>3 · Submit review</a></nav>
    <div className="metrics"><div><strong>{money(props.graph.edges.reduce((sum, edge) => sum + (edge.flowAmount ?? 0), 0))}</strong><span>Posted flow</span></div><div><strong>{props.graph.edges.length}</strong><span>Trace edges</span></div><div><strong>{props.workbench.pins?.length ?? 0}</strong><span>Pinned evidence</span></div><div><strong>{(props.workbench.hypothesis?.status ?? "UNKNOWN").replaceAll("_", " ")}</strong><span>AI status</span></div></div>
    {props.graph.edges.length < expectedEdges ? <div className="warning-banner" role="status">{expectedEdges - props.graph.edges.length} trace edge{expectedEdges - props.graph.edges.length === 1 ? "" : "s"} are missing from the visible graph.</div> : null}
    <div className="workbench-grid"><main className="stack"><section className="card" id="evidence-section"><div className="section-heading"><div><p className="eyebrow">Evidence basis</p><h2>Evidence and findings</h2></div><span className="badge warning">AI unavailable</span></div><Evidence items={props.workbench.evidence} /></section><Hypothesis value={props.workbench.hypothesis} /><Graph nodes={props.graph.nodes} edges={props.graph.edges} onExpand={props.onExpandGraph} /><section className="card"><div className="section-heading"><div><p className="eyebrow">Ledger view</p><h2>Discovered transactions</h2></div><span className="micro">{props.discovery?.cutoff ? `Cutoff ${props.discovery.cutoff}` : "Snapshot ledger"}</span></div><Transactions items={props.discovery?.transactions} /></section><section className="card" id="attribution-section"><div className="section-heading"><div><p className="eyebrow">Attribution</p><h2>Calculate a possible interval</h2></div></div><p className="muted">Select posted transactions that belong in the review. The server calculates bounds against this snapshot.</p><div className="edge-checks">{(props.discovery?.transactions ?? []).filter((item) => item.status === "posted").map((item) => <label key={item.id}><input type="checkbox" checked={props.selectedEdges.includes(item.id)} onChange={(event) => props.onSelectEdge(item.id, event.target.checked)} />{item.source} → {item.target} · {money(item.amountVnd ?? item.amount_vnd)}</label>)}</div><button className="button primary" type="button" disabled={props.busyAction === "investigate" || props.selectedEdges.length === 0} onClick={props.onCalculate}>{props.busyAction === "investigate" ? "Calculating…" : "Calculate interval"}</button></section></main><aside className="stack" aria-label="Case actions"><section className="card"><div className="section-heading"><div><p className="eyebrow">Evidence control</p><h2>Pin a trace edge</h2></div></div><label className="field-label" htmlFor="pin-edge">Trace edge</label><select id="pin-edge" className="field-input" value={props.pinEdgeId} onChange={(event) => props.onPinEdgeChange(event.target.value)}><option value="">Choose an edge</option>{props.graph.edges.map((edge) => <option value={edge.edgeId} key={edge.edgeId}>{edge.source} → {edge.target} · {money(edge.flowAmount)}</option>)}</select><label className="field-label" htmlFor="typology">Typology tag</label><select id="typology" className="field-input" value={props.typology} onChange={(event) => props.onTypologyChange(event.target.value)}><option value="SEED_HUB">Seed hub</option><option value="LAYERING">Layering</option><option value="CASHOUT">Cashout</option><option value="BENIGN">Benign</option></select><button className="button primary" type="button" disabled={props.busyAction === "pin" || !props.pinEdgeId} onClick={props.onPin}>{props.busyAction === "pin" ? "Pinning…" : "Pin selected edge"}</button></section><section className="card" id="review-section"><div className="section-heading"><div><p className="eyebrow">Maker review</p><h2>Submit disposition</h2></div><span className="badge neutral">Checker approval</span></div><label className="field-label" htmlFor="disposition">Disposition</label><select id="disposition" className="field-input" value={props.disposition} onChange={(event) => props.onDispositionChange(event.target.value)}><option value="ESCALATE">Escalate</option><option value="CLEAR">Clear</option><option value="MONITOR">Monitor</option></select><label className="field-label" htmlFor="reason">Reason and remaining uncertainty</label><textarea id="reason" className="field-input" value={props.reason} onChange={(event) => props.onReasonChange(event.target.value)} placeholder="Explain the evidence and remaining uncertainty." /><button className="button primary" type="button" disabled={props.busyAction === "feedback" || !props.reason.trim()} onClick={() => props.onFeedback("PENDING")}>{props.busyAction === "feedback" ? "Submitting…" : "Submit for checker review"}</button><button className="button secondary" type="button" disabled={props.busyAction === "accept" || !props.reason.trim()} onClick={() => props.onFeedback("ACCEPTED")}>{props.busyAction === "accept" ? "Accepting…" : "Accept current review"}</button></section><section className="card"><div className="section-heading"><div><p className="eyebrow">Review trail</p><h2>Activity and approvals</h2></div></div>{props.feedback.length ? <div className="timeline">{props.feedback.map((item, index) => <article className="timeline-item" key={`${item.createdAt}-${index}`}><strong>{item.analystId} · {item.disposition}</strong><span>{item.adjudicationStatus}</span><p>{item.reason}</p><small>{item.createdAt}</small></article>)}</div> : <div className="empty-state">No review activity has been recorded for this case.</div>}</section><section className="card"><div className="section-heading"><div><p className="eyebrow">Regulatory draft</p><h2>SAR draft</h2></div><span className="badge neutral">Human review required</span></div><p className="sar">{props.sar || "Load the draft after reviewing the case."}</p></section></aside></div>
  </div>;
}

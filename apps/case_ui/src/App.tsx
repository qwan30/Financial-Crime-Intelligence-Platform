import { useEffect, useMemo, useRef, useState } from "react";
import { calculateAttribution, expandGraph, loadDiscovery, loadFeedback, loadQueue, loadSar, loadWorkbench, pinEvidence, submitFeedback } from "./api";
import { CaseQueue } from "./components/CaseQueue";
import { SessionPanel } from "./components/SessionPanel";
import { Workbench } from "./components/Workbench";
import type { CaseSummary, DiscoveryResponse, FeedbackItem, TraceEdge, TraceNode, WorkbenchResponse } from "./types";

const initialGraph = { nodes: [] as TraceNode[], edges: [] as TraceEdge[] };
type Notification = { title: string; message: string; kind?: string; read: boolean; createdAt: string };

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [analyst, setAnalyst] = useState("maker");
  const [token, setToken] = useState("");
  const [connected, setConnected] = useState(false);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [query, setQuery] = useState("");
  const [dispositionFilter, setDispositionFilter] = useState("ALL");
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [workbench, setWorkbench] = useState<WorkbenchResponse | null>(null);
  const [discovery, setDiscovery] = useState<DiscoveryResponse | null>(null);
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [graph, setGraph] = useState(initialGraph);
  const [selectedEdges, setSelectedEdges] = useState<string[]>([]);
  const [pinEdgeId, setPinEdgeId] = useState("");
  const [typology, setTypology] = useState("SEED_HUB");
  const [reviewDisposition, setReviewDisposition] = useState("ESCALATE");
  const [reason, setReason] = useState("");
  const [sar, setSar] = useState("");
  const [snapshot, setSnapshot] = useState("");
  const [busyAction, setBusyAction] = useState("");
  const [queueOpen, setQueueOpen] = useState(true);
  const openCaseRequest = useRef(0);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [liveUpdates, setLiveUpdates] = useState(false);
  const [notice, setNotice] = useState<{ title: string; message: string; kind?: string }>({ title: "Ready.", message: "Connect to load the assigned queue." });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const pushNotification = (title: string, message: string, kind?: string) => setNotifications((current) => [{ title, message, kind, read: false, createdAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }, ...current].slice(0, 20));
  const show = (title: string, message: string, kind?: string) => {
    setNotice({ title, message, kind });
    pushNotification(title, message, kind);
  };

  const refreshQueue = async (): Promise<boolean> => {
    if (!token) return false;
    setBusyAction("queue");
    try {
      const result = await loadQueue(token, query.trim(), dispositionFilter);
      setCases(result.items ?? []);
      show("Queue loaded", `${result.total ?? result.items?.length ?? 0} assigned cases are available.`, "success");
      return true;
    } catch (error) {
      show("Queue unavailable", error instanceof Error ? error.message : "Unable to load the queue.", "error");
      return false;
    } finally {
      setBusyAction("");
    }
  };

  const connect = async () => {
    if (!analyst.trim() || !token.trim()) {
      show("Connection incomplete", "Enter both an analyst ID and bearer token.", "error");
      return;
    }
    if (await refreshQueue()) setConnected(true);
  };

  const openCase = async (caseId: string) => {
    const requestId = openCaseRequest.current + 1;
    openCaseRequest.current = requestId;
    const isCurrentRequest = () => openCaseRequest.current === requestId;
    setSelectedCaseId(caseId);
    setBusyAction("workbench");
    try {
      const snapshotData = await loadWorkbench(token, caseId);
      if (!isCurrentRequest()) return;
      setWorkbench(snapshotData);
      setSnapshot(snapshotData.case.snapshotHash);
      setGraph({ nodes: snapshotData.trace?.nodes ?? [], edges: snapshotData.trace?.edges ?? [] });
      setSelectedEdges([]);
      setPinEdgeId(snapshotData.trace?.edges?.[0]?.edgeId ?? "");
      let partialFailure = false;
      try {
        const nextDiscovery = await loadDiscovery(token, caseId);
        if (!isCurrentRequest()) return;
        setDiscovery(nextDiscovery);
      } catch (error) {
        if (!isCurrentRequest()) return;
        partialFailure = true;
        setDiscovery(null);
        pushNotification("Discovery unavailable", error instanceof Error ? error.message : "Unable to load discovered transactions.", "error");
      }
      try {
        const nextFeedback = await loadFeedback(token, caseId);
        if (!isCurrentRequest()) return;
        setFeedback(nextFeedback.items ?? []);
      } catch (error) {
        if (!isCurrentRequest()) return;
        partialFailure = true;
        setFeedback([]);
        pushNotification("Review trail unavailable", error instanceof Error ? error.message : "Unable to load review activity.", "error");
      }
      show("Case loaded", partialFailure ? "Workbench loaded, but one supporting panel needs a retry." : "Review the current snapshot and its evidence basis.", partialFailure ? "error" : "success");
    } catch (error) {
      if (!isCurrentRequest()) return;
      show("Case unavailable", error instanceof Error ? error.message : "Unable to load the case.", "error");
    } finally {
      if (isCurrentRequest()) setBusyAction("");
    }
  };

  const withCase = (action: () => Promise<void>, name: string) => async () => {
    setBusyAction(name);
    try {
      await action();
    } catch (error) {
      show("Action failed", error instanceof Error ? error.message : "The action could not be completed.", "error");
    } finally {
      setBusyAction("");
    }
  };

  const handleExpandGraph = async (nodeId: string) => {
    setBusyAction("graph");
    try {
      if (!selectedCaseId || !snapshot) return;
      const expanded = await expandGraph(token, selectedCaseId, snapshot, nodeId, graph.edges.map((edge) => edge.edgeId));
      setGraph({ nodes: expanded.nodes ?? [], edges: expanded.edges ?? [] });
    } catch (error) {
      show("Graph expansion failed", error instanceof Error ? error.message : "Unable to expand the graph.", "error");
    } finally {
      setBusyAction("");
    }
  };

  const handleCalculate = withCase(async () => {
    if (!selectedCaseId || !snapshot) return;
    const result = await calculateAttribution(token, selectedCaseId, snapshot, selectedEdges, discovery?.candidates?.[0]);
    if (result.snapshot_hash) setSnapshot(result.snapshot_hash);
    show("Investigation saved", `Possible attribution interval ${result.attribution?.lower_vnd ?? 0} – ${result.attribution?.upper_vnd ?? 0}.`, "success");
  }, "investigate");

  const handlePin = withCase(async () => {
    if (!selectedCaseId || !snapshot || !pinEdgeId) return;
    const result = await pinEvidence(token, selectedCaseId, snapshot, analyst, pinEdgeId, typology);
    setSnapshot(result.new_snapshot_hash ?? result.case?.snapshotHash ?? snapshot);
    show("Evidence pinned", "The selected trace edge is attached to the current snapshot.", "success");
    await openCase(selectedCaseId);
  }, "pin");

  const handleFeedback = async (status: "PENDING" | "ACCEPTED") => {
    setBusyAction(status === "ACCEPTED" ? "accept" : "feedback");
    try {
      if (!selectedCaseId || !snapshot || !reason.trim()) return;
      await submitFeedback(token, selectedCaseId, { analystId: analyst, disposition: reviewDisposition, reason: reason.trim(), snapshotHash: snapshot, adjudicationStatus: status });
      show(status === "ACCEPTED" ? "Review accepted" : "Review submitted", "The approval state is recorded against the current snapshot.", "success");
      const history = await loadFeedback(token, selectedCaseId);
      setFeedback(history.items ?? []);
    } catch (error) {
      show("Review failed", error instanceof Error ? error.message : "Unable to save the review.", "error");
    } finally {
      setBusyAction("");
    }
  };

  const handleSar = withCase(async () => {
    if (!selectedCaseId) return;
    const result = await loadSar(token, selectedCaseId);
    setSar(`${result.summary ?? result.narrative ?? "SAR draft generated from the reviewed snapshot."}\n\nStatus: ${result.status ?? "Draft"}\nHuman review required before filing.`);
  }, "sar");

  const handleSignOut = () => {
    setLiveUpdates(false);
    setToken("");
    setConnected(false);
    setCases([]);
    setWorkbench(null);
    setDiscovery(null);
    setFeedback([]);
    setSelectedCaseId("");
    show("Signed out", "Connect again to load an assigned queue.");
  };

  useEffect(() => {
    if (!liveUpdates || !selectedCaseId || !token) return undefined;
    const refresh = async () => {
      try {
        const next = await loadWorkbench(token, selectedCaseId);
        if (next.case.snapshotHash !== snapshot) {
          setWorkbench(next);
          setSnapshot(next.case.snapshotHash);
          setGraph({ nodes: next.trace?.nodes ?? [], edges: next.trace?.edges ?? [] });
          pushNotification("Case updated", "A newer snapshot is available in the workbench.", "success");
        }
      } catch (error) {
        pushNotification("Live update unavailable", error instanceof Error ? error.message : "Unable to refresh the case.", "error");
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 30_000);
    return () => window.clearInterval(timer);
  }, [liveUpdates, selectedCaseId, token, snapshot]);

  const title = useMemo(() => connected ? `${analyst} · protected pilot` : "Not connected", [analyst, connected]);

  return <div className="app-shell">
    <header className="topbar"><div className="brand"><span className="brand-mark">F</span><div><strong>FCIP Analyst Workbench</strong><span>Evidence-first financial crime review</span></div></div><div className="top-actions"><span className="identity">{title}</span><div className="notification-wrap"><button className="notification-toggle" type="button" onClick={() => { setNotificationsOpen((current) => !current); setNotifications((current) => current.map((item) => ({ ...item, read: true }))); }} aria-expanded={notificationsOpen} aria-controls="notification-panel">Alerts <span>{notifications.filter((item) => !item.read).length}</span></button><div id="notification-panel" className={`notification-panel ${notificationsOpen ? "" : "hidden"}`}><div className="section-heading"><h2>Notifications</h2><button className="button secondary" type="button" onClick={() => setNotifications([])}>Clear</button></div>{notifications.length ? notifications.map((item, index) => <article className={`notification-item ${item.kind ?? ""}`} key={`${item.createdAt}-${index}`}><strong>{item.title}</strong><div>{item.message}</div><small>{item.createdAt}</small></article>) : <div className="empty-state">No notifications yet.</div>}</div></div><button className="theme-toggle" type="button" onClick={() => setTheme((current) => current === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>{theme === "dark" ? "Light" : "Dark"}</button></div></header>
    <div className="app-grid"><aside className={`sidebar ${queueOpen ? "mobile-open" : ""}`}><SessionPanel analyst={analyst} token={token} loading={busyAction === "queue"} connected={connected} onAnalystChange={setAnalyst} onTokenChange={setToken} onConnect={connect} onSignOut={handleSignOut} />{connected ? <CaseQueue cases={cases} selectedId={selectedCaseId} query={query} disposition={dispositionFilter} loading={busyAction === "queue"} onQueryChange={setQuery} onDispositionChange={setDispositionFilter} onRefresh={refreshQueue} onSelect={openCase} /> : null}</aside><main className="main-content" id="main-content"><button className="queue-mobile-toggle button secondary" type="button" aria-controls="case-queue" aria-expanded={queueOpen} onClick={() => setQueueOpen((current) => !current)}>{queueOpen ? "Hide case queue" : "Show case queue"}</button><div className={`notice ${notice.kind ?? ""}`} role="status" aria-live="polite"><strong>{notice.title}</strong><span>{notice.message}</span></div>{workbench ? <Workbench workbench={workbench} discovery={discovery} feedback={feedback} graph={graph} selectedEdges={selectedEdges} pinEdgeId={pinEdgeId} typology={typology} disposition={reviewDisposition} reason={reason} sar={sar} busyAction={busyAction} liveUpdates={liveUpdates} onLiveToggle={() => setLiveUpdates((current) => !current)} onExpandGraph={handleExpandGraph} onSelectEdge={(edgeId, checked) => setSelectedEdges((current) => checked ? [...current, edgeId] : current.filter((item) => item !== edgeId))} onPinEdgeChange={setPinEdgeId} onTypologyChange={setTypology} onCalculate={handleCalculate} onPin={handlePin} onDispositionChange={setReviewDisposition} onReasonChange={setReason} onFeedback={handleFeedback} onLoadSar={handleSar} /> : <div className="empty-state welcome"><strong>Choose a case to begin.</strong><span>Review transactions, evidence, attribution bounds, and approval ownership from one snapshot.</span></div>}</main></div>
  </div>;
}

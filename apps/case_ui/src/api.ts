import type {
  CaseSummary,
  DiscoveryResponse,
  FeedbackResponse,
  TraceEdge,
  TraceNode,
  WorkbenchResponse,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(status: number, code: string | undefined, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

type Envelope = { data?: unknown; success?: boolean; error?: { code?: string; message?: string } };

function asEnvelope(value: unknown): Envelope | undefined {
  return typeof value === "object" && value !== null ? value as Envelope : undefined;
}

function explain(status: number, code: string | undefined, message: string | undefined): string {
  if (status === 401) return "Authentication failed. Check the bearer token and try again.";
  if (status === 403) return "This action is restricted by the current analyst or reviewer role.";
  if (status === 409 || code === "SNAPSHOT_CONFLICT") {
    return "This case changed in another session. Refresh the workbench and retry with the latest snapshot.";
  }
  if (status === 428 || code === "SNAPSHOT_REQUIRED") {
    return "The server needs the current snapshot before saving. Refresh the workbench and retry.";
  }
  if (status === 503) return "Persistence is unavailable for this pilot. The change was not saved.";
  return message ?? `Request failed (${status}). Try again.`;
}

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...init, headers });
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  const envelope = asEnvelope(payload);
  if (!response.ok || envelope?.success === false) {
    const error = envelope?.error;
    throw new ApiError(response.status, error?.code, explain(response.status, error?.code, error?.message));
  }
  if (envelope?.data !== undefined) {
    return envelope.data as T;
  }
  return payload as T;
}

export function loadQueue(token: string, query: string, disposition: string): Promise<{ items: CaseSummary[]; total?: number }> {
  const params = new URLSearchParams({ limit: "50" });
  if (query) params.set("q", query);
  if (disposition !== "ALL") params.set("disposition", disposition);
  return request(`/cases?${params.toString()}`, token);
}

export function loadWorkbench(token: string, caseId: string): Promise<WorkbenchResponse> {
  return request(`/cases/${encodeURIComponent(caseId)}/workbench`, token);
}

export function loadDiscovery(token: string, caseId: string): Promise<DiscoveryResponse> {
  return request(`/cases/${encodeURIComponent(caseId)}/discovery?q=hub`, token);
}

export function loadFeedback(token: string, caseId: string): Promise<FeedbackResponse> {
  return request(`/cases/${encodeURIComponent(caseId)}/feedback`, token);
}

export function expandGraph(token: string, caseId: string, snapshotHash: string, nodeId: string, knownEdgeIds: string[]) {
  return request<{ nodes?: TraceNode[]; edges?: TraceEdge[] }>(`/cases/${encodeURIComponent(caseId)}/graph/expand`, token, {
    method: "POST",
    body: JSON.stringify({ nodeId, knownEdgeIds, snapshotHash }),
  });
}

export function calculateAttribution(token: string, caseId: string, snapshotHash: string, edgeIds: string[], candidate?: NonNullable<DiscoveryResponse["candidates"]>[number]) {
  return request<{ snapshot_hash?: string; attribution?: { lower_vnd?: number; upper_vnd?: number } }>(
    `/cases/${encodeURIComponent(caseId)}/investigation`,
    token,
    {
      method: "POST",
      headers: { "If-Match": snapshotHash },
      body: JSON.stringify({
        query: candidate?.kind ?? "hub",
        account_id: candidate?.account_id ?? "hub",
        entity_id: candidate?.entity_id ?? "entity-hub",
        assessment: "candidate",
        edge_ids: edgeIds,
        include_opening: false,
      }),
    },
  );
}

export function pinEvidence(token: string, caseId: string, snapshotHash: string, analystId: string, edgeId: string, typologyTag: string) {
  return request<{ new_snapshot_hash?: string; case?: { snapshotHash?: string } }>(
    `/cases/${encodeURIComponent(caseId)}/evidence/pin`,
    token,
    {
      method: "POST",
      headers: { "If-Match": snapshotHash },
      body: JSON.stringify({ edge_id: edgeId, analyst_id: analystId, is_pinned: true, typology_tag: typologyTag }),
    },
  );
}

export function submitFeedback(token: string, caseId: string, payload: Record<string, unknown>) {
  return request(`/cases/${encodeURIComponent(caseId)}/feedback`, token, { method: "POST", body: JSON.stringify(payload) });
}

export function loadSar(token: string, caseId: string) {
  return request<{ summary?: string; narrative?: string; status?: string }>(`/cases/${encodeURIComponent(caseId)}/sar`, token);
}

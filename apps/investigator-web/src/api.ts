export type ErrorDetail = {
  code: string;
  message: string;
};

export type SuccessEnvelope<T> = {
  success: true;
  data: T;
  error: null;
};

export type ErrorEnvelope = {
  success: false;
  data: null;
  error: ErrorDetail;
};

export type CaseResponse = {
  caseId: string;
  seedEntity: string;
  evidenceIds: string[];
  traceEdgeIds: string[];
  createdAt: string;
  snapshotHash: string;
};

export type EvidencePolarity =
  | "SUPPORTING"
  | "MITIGATING"
  | "MISSING"
  | "UNKNOWN";

export type EvidenceCategory =
  | "OBSERVED"
  | "DERIVED"
  | "RULE"
  | "MODEL"
  | "TRACE"
  | "ANALYST";

export type EvidenceResponse = {
  evidenceId: string;
  category: string;
  sourceReference: string;
  polarity: string;
  snapshotTime: string;
  generationMethodVersion: string;
  payloadSummary: string;
  integrityHash: string;
  confidence?: number | null;
};
export type TypologyTag =
  | "SEED_HUB"
  | "SMURFING"
  | "SHELL_CORP"
  | "LAYERING"
  | "CASHOUT"
  | "CRYPTO_OTC"
  | "BENIGN";


export type TraceNodeResponse = {
  nodeId: string;
  entityType: string;
  riskScore: number | null;
  isSeed: boolean;
  isContext: boolean;
  accountHolderName: string | null;
  bankShortName: string | null;
  accountLast4: string | null;
  badge: TypologyTag | null;
};

export type TraceEdgeResponse = {
  edgeId: string;
  source: string;
  target: string;
  flowAmount: number;
  relationshipType: string;
  identityConfidence: number;
  currency: string | null;
  timestamp: string | null;
};

export type TraceGraphResponse = {
  nodes: TraceNodeResponse[];
  edges: TraceEdgeResponse[];
  isTruncated: boolean;
  totalHops: number;
  hopByNodeId: Record<string, number>;
  timeMin: string | null;
  timeMax: string | null;
  unknownTimeEdgeCount: number;
};

export type MaterialClaimResponse = {
  claimText: string;
  citedEvidenceIds: string[];
};

export type HypothesisStatus =
  | "HYPOTHESIS_GENERATED"
  | "INSUFFICIENT_EVIDENCE"
  | "AI_UNAVAILABLE"
  | "AI_INVALID_OUTPUT";

export type HypothesisResponse = {
  hypothesisId: string;
  caseId: string;
  status: string;
  summary: string;
  claims: MaterialClaimResponse[];
  generatedAt: string;
  modelVersion?: string | null;
};

export type PinnedEvidenceResponse = {
  edgeId: string;
  evidenceId: string;
  analystId: string;
  typologyTag: TypologyTag | null;
  updatedAt: string;
  transaction: TraceEdgeResponse;
};

export type PinEvidenceRequest = {
  edge_id: string;
  analyst_id: string;
  is_pinned: boolean;
  typology_tag: TypologyTag | null;
};

export type PinEvidenceResult = {
  new_snapshot_hash?: string;
  newSnapshotHash?: string;
  case: CaseResponse;
  evidence: EvidenceResponse[];
  pins: PinnedEvidenceResponse[];
};

export type PinEvidenceEnvelope =
  | SuccessEnvelope<PinEvidenceResult>
  | ErrorEnvelope;

export type ExpandGraphRequest = {
  nodeId: string;
  knownEdgeIds: string[];
  snapshotHash: string;
};

export type TraceEnvelope =
  | SuccessEnvelope<TraceGraphResponse>
  | ErrorEnvelope;

export type WorkbenchData = {
  case: CaseResponse;
  evidence: EvidenceResponse[];
  trace: TraceGraphResponse;
  hypothesis: HypothesisResponse;
  pins: PinnedEvidenceResponse[];
  pinningAvailable: boolean;
  hypothesisSnapshotHash: string | null;
};
export type Disposition =
  | "CONFIRMED_SUSPICIOUS"
  | "FALSE_POSITIVE"
  | "ESCALATE"
  | "INSUFFICIENT_EVIDENCE";

export type AdjudicationStatus = "PENDING" | "ACCEPTED" | "REJECTED";

export type FeedbackRequest = {
  eventId: string;
  analystId: string;
  disposition: Disposition;
  reason: string;
  createdAt: string;
  modelVersion?: string | null;
  snapshotHash: string;
  adjudicationStatus?: AdjudicationStatus;
};

export type FeedbackEventResponse = {
  eventId: string;
  analystId: string;
  caseId: string;
  disposition: Disposition;
  reason: string;
  createdAt: string;
  snapshotHash: string;
  modelVersion?: string | null;
  adjudicationStatus: AdjudicationStatus;
};

export type FeedbackListResult = {
  caseId: string;
  items: FeedbackEventResponse[];
};

export type CaseQueueItemResponse = {
  caseId: string;
  seedEntity: string;
  createdAt: string;
  snapshotHash: string;
  evidenceCount: number;
  traceEdgeCount: number;
  maxRiskScore: number | null;
  totalFlowAmount: number;
  pinCount: number;
  feedbackCount: number;
  latestDisposition: string | null;
  latestAdjudicationStatus: string | null;
};

export type CaseListResult = {
  items: CaseQueueItemResponse[];
  total: number;
};

export type FetchCasesParams = {
  limit?: number;
  offset?: number;
  disposition?: string;
  q?: string;
};

export type SarReportResponse = {
  caseId: string;
  generatedAt: string;
  seedEntity: string;
  snapshotHash: string;
  pinCount: number;
  totalPinnedAmount: number;
  supportingEvidenceCount: number;
  mitigatingEvidenceCount: number;
  latestDisposition: string | null;
  hypothesisStatus: string;
  hypothesisSummary: string;
  markdownReport: string;
};

export type SessionAuth = {
  apiToken: string;
  analystId: string;
};

export type CaseEnvelope = SuccessEnvelope<CaseResponse> | ErrorEnvelope;
export type CaseListEnvelope = SuccessEnvelope<CaseListResult> | ErrorEnvelope;
export type WorkbenchEnvelope = SuccessEnvelope<WorkbenchData> | ErrorEnvelope;
export type FeedbackEnvelope =
  | SuccessEnvelope<Record<string, unknown>>
  | ErrorEnvelope;
export type FeedbackListEnvelope =
  | SuccessEnvelope<FeedbackListResult>
  | ErrorEnvelope;
export type SarReportEnvelope =
  | SuccessEnvelope<SarReportResponse>
  | ErrorEnvelope;

export type HypothesisEnvelope =
  | SuccessEnvelope<{
      snapshotHash: string;
      hypothesis: HypothesisResponse;
    }>
  | ErrorEnvelope;

const SESSION_API_TOKEN_KEY = "fc.session.apiToken";
const SESSION_ANALYST_ID_KEY = "fc.session.analystId";

type RequestEnvelopeOptions = {
  method?: string;
  headers?: Record<string, string>;
  body?: string;
  signal?: AbortSignal;
  fallbackCode: string;
  networkErrorMessage?: string;
  token?: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readSessionValue(key: string): string {
  try {
    if (typeof sessionStorage !== "undefined") {
      return (sessionStorage.getItem(key) ?? "").trim();
    }
  } catch {
    return "";
  }
  return "";
}

function writeSessionValue(key: string, value: string): void {
  try {
    if (typeof sessionStorage !== "undefined") {
      const trimmed = value.trim();
      if (trimmed) {
        sessionStorage.setItem(key, trimmed);
      } else {
        sessionStorage.removeItem(key);
      }
    }
  } catch {
    return;
  }
}

export function getSessionAuth(): SessionAuth {
  const sessionToken = readSessionValue(SESSION_API_TOKEN_KEY);
  const envRaw = import.meta.env.VITE_CASE_API_TOKEN;
  const envToken = typeof envRaw === "string" ? envRaw.trim() : "";
  return {
    apiToken: sessionToken || envToken,
    analystId: readSessionValue(SESSION_ANALYST_ID_KEY),
  };
}

export function setSessionAuth(auth: Partial<SessionAuth>): SessionAuth {
  if (auth.apiToken !== undefined) {
    writeSessionValue(SESSION_API_TOKEN_KEY, auth.apiToken);
  }
  if (auth.analystId !== undefined) {
    writeSessionValue(SESSION_ANALYST_ID_KEY, auth.analystId);
  }
  return getSessionAuth();
}

export function clearSessionAuth(): SessionAuth {
  writeSessionValue(SESSION_API_TOKEN_KEY, "");
  writeSessionValue(SESSION_ANALYST_ID_KEY, "");
  return getSessionAuth();
}

function readConfiguredApiToken(overrideToken?: string): string {
  if (typeof overrideToken === "string" && overrideToken.trim()) {
    return overrideToken.trim();
  }
  return getSessionAuth().apiToken;
}

export function buildHeaders(
  baseHeaders?: Record<string, string>,
  overrideToken?: string
): Record<string, string> {
  const headers: Record<string, string> = { ...baseHeaders };
  const token = readConfiguredApiToken(overrideToken);
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

function makeErrorEnvelope(code: string, message: string): ErrorEnvelope {
  return {
    success: false,
    data: null,
    error: { code, message },
  };
}

function formatHttpFallbackMessage(res: Response, rawText: string): string {
  const hasStatus = typeof res.status === "number";
  const statusText = typeof res.statusText === "string" ? res.statusText.trim() : "";
  const statusPrefix = hasStatus
    ? `HTTP ${res.status}${statusText ? ` ${statusText}` : ""}`
    : "Unexpected server response";
  const snippet = rawText
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 120);
  if (
    !snippet ||
    (statusText && snippet.toLowerCase().includes(statusText.toLowerCase()))
  ) {
    return statusPrefix;
  }
  return `${statusPrefix}: ${snippet}`;
}

function extractErrorMessage(parsed: unknown, res: Response): string {
  let detail = "";
  if (isRecord(parsed)) {
    if (isRecord(parsed.error) && typeof parsed.error.message === "string") {
      detail = parsed.error.message.trim();
    } else if (typeof parsed.error === "string") {
      detail = parsed.error.trim();
    } else if (typeof parsed.detail === "string") {
      detail = parsed.detail.trim();
    } else if (Array.isArray(parsed.detail)) {
      detail = parsed.detail
        .map((item) => (isRecord(item) && typeof item.msg === "string" ? item.msg.trim() : ""))
        .filter(Boolean)
        .join("; ");
    } else if (typeof parsed.message === "string") {
      detail = parsed.message.trim();
    }
  }

  if (detail) {
    return typeof res.status === "number" ? `HTTP ${res.status}: ${detail}` : detail;
  }
  return formatHttpFallbackMessage(res, "");
}

async function parseEnvelope<T>(
  res: Response,
  fallbackCode: string
): Promise<SuccessEnvelope<T> | ErrorEnvelope> {
  let parsed: unknown;
  if (typeof res.text === "function") {
    const rawText = await res.text();
    try {
      parsed = JSON.parse(rawText);
    } catch {
      return makeErrorEnvelope(fallbackCode, formatHttpFallbackMessage(res, rawText));
    }
  } else {
    try {
      parsed = await res.json();
    } catch {
      return makeErrorEnvelope(fallbackCode, formatHttpFallbackMessage(res, ""));
    }
  }

  if (
    isRecord(parsed) &&
    parsed.success === true &&
    "data" in parsed &&
    parsed.data !== null &&
    parsed.data !== undefined &&
    res.ok !== false
  ) {
    return {
      success: true,
      data: parsed.data as T,
      error: null,
    };
  }

  if (
    isRecord(parsed) &&
    parsed.success === false &&
    isRecord(parsed.error) &&
    typeof parsed.error.code === "string" &&
    parsed.error.code.trim().length > 0 &&
    typeof parsed.error.message === "string"
  ) {
    return {
      success: false,
      data: null,
      error: {
        code: parsed.error.code,
        message: parsed.error.message,
      },
    };
  }

  const code =
    isRecord(parsed) &&
    isRecord(parsed.error) &&
    typeof parsed.error.code === "string" &&
    parsed.error.code.trim().length > 0
      ? parsed.error.code
      : fallbackCode;

  return makeErrorEnvelope(code, extractErrorMessage(parsed, res));
}

async function requestEnvelope<T>(
  url: string,
  options: RequestEnvelopeOptions
): Promise<SuccessEnvelope<T> | ErrorEnvelope> {
  const headers = buildHeaders(options.headers, options.token);

  const init: RequestInit = {};
  if (options.method) init.method = options.method;
  if (Object.keys(headers).length > 0) init.headers = headers;
  if (options.body !== undefined) init.body = options.body;
  if (options.signal !== undefined) init.signal = options.signal;

  try {
    const res =
      Object.keys(init).length > 0 ? await fetch(url, init) : await fetch(url);
    return await parseEnvelope<T>(res, options.fallbackCode);
  } catch (err: unknown) {
    const message =
      err instanceof Error
        ? err.message
        : (options.networkErrorMessage ?? "Unknown network error");
    return makeErrorEnvelope(options.fallbackCode, message);
  }
}

export async function fetchCases(
  params?: FetchCasesParams,
  baseUrl = "",
  signal?: AbortSignal
): Promise<CaseListEnvelope> {
  const searchParams = new URLSearchParams();
  if (params?.limit !== undefined) {
    searchParams.set("limit", String(params.limit));
  }
  if (params?.offset !== undefined) {
    searchParams.set("offset", String(params.offset));
  }
  if (params?.disposition && params.disposition.trim()) {
    searchParams.set("disposition", params.disposition.trim());
  }
  if (params?.q && params.q.trim()) {
    searchParams.set("q", params.q.trim());
  }
  const query = searchParams.toString();
  const url = `${baseUrl}/cases${query ? `?${query}` : ""}`;

  return requestEnvelope<CaseListResult>(url, {
    signal,
    fallbackCode: "FETCH_CASES_ERROR",
    networkErrorMessage: "Network error fetching cases",
  });
}

export async function fetchFeedbackHistory(
  caseId: string,
  baseUrl = "",
  signal?: AbortSignal
): Promise<FeedbackListEnvelope> {
  return requestEnvelope<FeedbackListResult>(
    `${baseUrl}/cases/${encodeURIComponent(caseId)}/feedback`,
    {
      signal,
      fallbackCode: "FETCH_FEEDBACK_ERROR",
      networkErrorMessage: "Network error fetching feedback history",
    }
  );
}

export async function fetchSarReport(
  caseId: string,
  baseUrl = "",
  signal?: AbortSignal
): Promise<SarReportEnvelope> {
  return requestEnvelope<SarReportResponse>(
    `${baseUrl}/cases/${encodeURIComponent(caseId)}/sar`,
    {
      signal,
      fallbackCode: "FETCH_SAR_ERROR",
      networkErrorMessage: "Network error fetching SAR report",
    }
  );
}

export async function fetchWorkbenchData(
  caseId: string,
  baseUrl = "",
  signal?: AbortSignal
): Promise<WorkbenchEnvelope> {
  return requestEnvelope<WorkbenchData>(
    `${baseUrl}/cases/${encodeURIComponent(caseId)}/workbench`,
    {
      signal,
      fallbackCode: "FETCH_ERROR",
    }
  );
}

export async function pinEvidence(
  caseId: string,
  request: PinEvidenceRequest,
  snapshotHash: string,
  signal?: AbortSignal
): Promise<PinEvidenceEnvelope> {
  const cleanHash = snapshotHash.replace(/^"|"$/g, "");
  return requestEnvelope<PinEvidenceResult>(
    `/cases/${encodeURIComponent(caseId)}/evidence/pin`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "If-Match": `"${cleanHash}"`,
      },
      body: JSON.stringify(request),
      signal,
      fallbackCode: "PIN_EVIDENCE_ERROR",
    }
  );
}

export async function expandGraph(
  caseId: string,
  request: ExpandGraphRequest,
  signal?: AbortSignal
): Promise<TraceEnvelope> {
  return requestEnvelope<TraceGraphResponse>(
    `/cases/${encodeURIComponent(caseId)}/graph/expand`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
      signal,
      fallbackCode: "EXPAND_GRAPH_ERROR",
    }
  );
}

export async function refreshHypothesis(
  caseId: string,
  snapshotHash: string,
  signal?: AbortSignal
): Promise<HypothesisEnvelope> {
  return requestEnvelope<{
    snapshotHash: string;
    hypothesis: HypothesisResponse;
  }>(`/cases/${encodeURIComponent(caseId)}/hypothesis`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ snapshotHash }),
    signal,
    fallbackCode: "REFRESH_HYPOTHESIS_ERROR",
  });
}

export async function fetchCase(
  caseId: string,
  baseUrl = ""
): Promise<CaseEnvelope> {
  return requestEnvelope<CaseResponse>(
    `${baseUrl}/cases/${encodeURIComponent(caseId)}`,
    {
      fallbackCode: "FETCH_ERROR",
      networkErrorMessage: "Network error fetching case",
    }
  );
}

export async function submitFeedback(
  caseId: string,
  feedback: FeedbackRequest,
  baseUrl = ""
): Promise<FeedbackEnvelope> {
  return requestEnvelope<Record<string, unknown>>(
    `${baseUrl}/cases/${encodeURIComponent(caseId)}/feedback`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(feedback),
      fallbackCode: "SUBMIT_FEEDBACK_ERROR",
      networkErrorMessage: "Network error submitting feedback",
    }
  );
}

export type Disposition = "ESCALATE" | "CLEAR" | "MONITOR";

export interface CaseSummary {
  caseId: string;
  seedEntity: string;
  latestDisposition?: string;
  traceEdgeCount?: number;
  totalFlowAmount?: number;
  evidenceCount?: number;
}

export interface TraceNode {
  nodeId: string;
  entityType?: string;
  riskScore?: number;
  isSeed?: boolean;
}

export interface TraceEdge {
  edgeId: string;
  source: string;
  target: string;
  flowAmount?: number;
  relationshipType?: string;
}

export interface EvidenceItem {
  category?: string;
  sourceReference?: string;
  payloadSummary?: string;
}

export interface Hypothesis {
  status?: string;
  summary?: string;
  claims?: Array<{ statement?: string; claim?: string; text?: string }>;
}

export interface WorkbenchResponse {
  case: {
    caseId: string;
    seedEntity?: string;
    createdAt?: string;
    snapshotHash: string;
    traceEdgeIds?: string[];
  };
  evidence?: EvidenceItem[];
  pins?: unknown[];
  trace?: { nodes?: TraceNode[]; edges?: TraceEdge[]; isTruncated?: boolean };
  hypothesis?: Hypothesis;
}

export interface Transaction {
  id: string;
  source: string;
  target: string;
  amountVnd?: number;
  amount_vnd?: number;
  status?: string;
}

export interface DiscoveryResponse {
  cutoff?: string;
  transactions?: Transaction[];
  candidates?: Array<{ kind?: string; account_id?: string; entity_id?: string }>;
}

export interface FeedbackItem {
  analystId?: string;
  disposition?: string;
  reason?: string;
  adjudicationStatus?: string;
  snapshotHash?: string;
  createdAt?: string;
}

export interface FeedbackResponse {
  items?: FeedbackItem[];
}

export interface ApiErrorShape {
  code?: string;
  message?: string;
}

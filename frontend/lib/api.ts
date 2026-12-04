import { getAccessToken } from "@/lib/auth";
import type {
  AssignCaseRequest,
  AuditEventResponse,
  CommentCreateRequest,
  CompleteUploadResponse,
  FraudSignalResponse,
  MembershipResponse,
  PolicyDetailResponse,
  PolicyResponse,
  PolicyVersionResponse,
  PresignUploadRequest,
  PresignUploadResponse,
  ReturnCaseResponse,
  ReviewCaseRequest,
  ReviewerCommentResponse,
  SubmitReturnRequest,
  TenantMeResponse,
} from "@/lib/api-client/schema";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type CustomerReason =
  | "not_liked"
  | "doesnt_fit"
  | "defective"
  | "wrong_item";

export type Verdict =
  | "auto_approved"
  | "seller_fault"
  | "needs_review"
  | "fraud_review";

export interface CatalogItem {
  sku: string;
  name: string;
  category: string;
  reference_image_path: string;
}

export interface ReturnCase {
  return_id: string;
  order_id: string;
  sku: string;
  customer_reason: CustomerReason;
  verdict: Verdict;
  similarity_score: number;
  damage_score: number;
  policy_eligible: boolean;
  rule_id: string;
  explanation: string;
  reviewer_action: string | null;
  reviewer_reason: string | null;
  image_path: string;
  created_at: string;
}

export interface DashboardStats {
  total: number;
  by_verdict: { verdict: string; count: number }[];
  recent: ReturnCase[];
}

export const REASON_LABELS: Record<CustomerReason, string> = {
  not_liked: "Didn't like it",
  doesnt_fit: "Doesn't fit",
  defective: "Defective / damaged",
  wrong_item: "Wrong item received",
};

export const VERDICT_LABELS: Record<Verdict, string> = {
  auto_approved: "Auto-approved",
  seller_fault: "Seller-fault",
  needs_review: "Needs review",
  fraud_review: "Fraud review",
};

export const STATUS_LABELS: Record<string, string> = {
  submitted: "Submitted",
  analyzing: "Analyzing",
  pending_review: "Pending review",
  approved: "Approved",
  rejected: "Rejected",
  refunded: "Refunded",
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isForbidden(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403;
}

async function parseError(res: Response): Promise<string> {
  const body = await res.json().catch(() => ({}));
  if (typeof body.detail === "string") return body.detail;
  if (body.message) return String(body.message);
  if (body.error?.message) return String(body.error.message);
  return res.statusText || "Request failed";
}

export async function apiV1<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const message = await parseError(res);
    throw new ApiError(message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function fileUrl(path: string): string {
  const name = path.replace(/\\/g, "/").split("/").pop() ?? "";
  if (path.includes("catalog") || path.includes("Catalog")) {
    return `${API_BASE}/files/catalog/${name}`;
  }
  return `${API_BASE}/files/evidence/${name}`;
}

/** ── Legacy demo API (no auth) ── */

export async function fetchCatalog(): Promise<CatalogItem[]> {
  const res = await fetch(`${API_BASE}/api/catalog`);
  if (!res.ok) throw new Error("Failed to load catalog");
  return res.json();
}

export async function submitReturn(body: {
  order_id: string;
  sku: string;
  reason: CustomerReason;
  image_base64: string;
}): Promise<ReturnCase> {
  const res = await fetch(`${API_BASE}/api/returns`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Failed to submit return");
  }
  return res.json();
}

export async function fetchReturns(params?: {
  verdict?: string;
  reason?: string;
  include_auto_approved?: boolean;
}): Promise<ReturnCase[]> {
  const q = new URLSearchParams();
  if (params?.verdict) q.set("verdict", params.verdict);
  if (params?.reason) q.set("reason", params.reason);
  if (params?.include_auto_approved) q.set("include_auto_approved", "true");
  const res = await fetch(`${API_BASE}/api/returns?${q.toString()}`);
  if (!res.ok) throw new Error("Failed to load returns");
  return res.json();
}

export async function reviewReturn(
  returnId: string,
  action: Verdict,
  reason: string
): Promise<ReturnCase> {
  const res = await fetch(`${API_BASE}/api/returns/${returnId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, reason }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Failed to record review");
  }
  return res.json();
}

export async function fetchDashboard(): Promise<DashboardStats> {
  const res = await fetch(`${API_BASE}/api/dashboard`);
  if (!res.ok) throw new Error("Failed to load dashboard");
  return res.json();
}

/** ── v1 tenant API ── */

export async function v1ListReturns(params?: {
  status?: string;
  assigned_to?: string;
  review_queue?: boolean;
  limit?: number;
  offset?: number;
}): Promise<ReturnCaseResponse[]> {
  const q = new URLSearchParams();
  if (params?.status) q.set("status", params.status);
  if (params?.assigned_to) q.set("assigned_to", params.assigned_to);
  if (params?.review_queue) q.set("review_queue", "true");
  if (params?.limit != null) q.set("limit", String(params.limit));
  if (params?.offset != null) q.set("offset", String(params.offset));
  const qs = q.toString();
  return apiV1(`/v1/returns${qs ? `?${qs}` : ""}`);
}

export async function v1GetReturn(caseId: string): Promise<ReturnCaseResponse> {
  return apiV1(`/v1/returns/${caseId}`);
}

export async function v1SubmitReturn(
  body: SubmitReturnRequest
): Promise<ReturnCaseResponse> {
  return apiV1("/v1/returns", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function v1ReviewReturn(
  caseId: string,
  body: ReviewCaseRequest
): Promise<ReturnCaseResponse> {
  return apiV1(`/v1/returns/${caseId}/review`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function v1AssignReturn(
  caseId: string,
  body: AssignCaseRequest
): Promise<ReturnCaseResponse> {
  return apiV1(`/v1/returns/${caseId}/assign`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function v1AddComment(
  caseId: string,
  body: CommentCreateRequest
): Promise<ReviewerCommentResponse> {
  return apiV1(`/v1/returns/${caseId}/comments`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function v1PresignUpload(
  body: PresignUploadRequest
): Promise<PresignUploadResponse> {
  return apiV1("/v1/uploads/presign", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function v1CompleteUpload(objectKey: string): Promise<CompleteUploadResponse> {
  return apiV1("/v1/uploads/complete", {
    method: "POST",
    body: JSON.stringify({ object_key: objectKey }),
  });
}

export async function uploadEvidenceFile(file: File): Promise<{
  object_key: string;
  content_type: string;
  size_bytes: number;
}> {
  const presign = await v1PresignUpload({
    content_type: file.type,
    size_bytes: file.size,
  });
  const putUrl = presign.url.startsWith("http") ? presign.url : `${API_BASE}${presign.url}`;
  const headers = new Headers(presign.headers);
  const token = getAccessToken();
  // Local storage "presigns" an authenticated API route. S3 URLs must stay unsigned.
  if (token && putUrl.startsWith(API_BASE)) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const put = await fetch(putUrl, {
    method: "PUT",
    headers,
    body: file,
  });
  if (!put.ok) throw new Error("Image upload failed");
  const completed = await v1CompleteUpload(presign.object_key);
  return {
    object_key: completed.object_key,
    content_type: completed.content_type,
    size_bytes: file.size,
  };
}

export async function v1ListFraudSignals(
  caseId: string
): Promise<FraudSignalResponse[]> {
  return apiV1(`/v1/returns/${caseId}/fraud-signals`);
}

export async function v1ListAuditEvents(params?: {
  event_type?: string;
  resource_id?: string;
  limit?: number;
  offset?: number;
}): Promise<AuditEventResponse[]> {
  const q = new URLSearchParams();
  if (params?.event_type) q.set("event_type", params.event_type);
  if (params?.resource_id) q.set("resource_id", params.resource_id);
  if (params?.limit != null) q.set("limit", String(params.limit));
  if (params?.offset != null) q.set("offset", String(params.offset));
  const qs = q.toString();
  return apiV1(`/v1/audit/events${qs ? `?${qs}` : ""}`);
}

export async function v1ListPolicies(): Promise<PolicyResponse[]> {
  return apiV1("/v1/policies");
}

export async function v1GetPolicy(policyId: string): Promise<PolicyDetailResponse> {
  return apiV1(`/v1/policies/${policyId}`);
}

export async function v1CreatePolicy(name: string): Promise<PolicyResponse> {
  return apiV1("/v1/policies", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export async function v1CreatePolicyVersion(
  policyId: string,
  rules: Record<string, unknown> = {},
  thresholds: Record<string, unknown> = {}
): Promise<PolicyVersionResponse> {
  return apiV1(`/v1/policies/${policyId}/versions`, {
    method: "POST",
    body: JSON.stringify({ rules, thresholds }),
  });
}

export async function v1PublishPolicyVersion(
  versionId: string
): Promise<PolicyVersionResponse> {
  return apiV1(`/v1/policies/versions/${versionId}/publish`, { method: "POST" });
}

export async function v1ListMemberships(): Promise<MembershipResponse[]> {
  return apiV1("/v1/tenants/memberships");
}

export async function v1UpdateMembershipRole(
  membershipId: string,
  role: string
): Promise<MembershipResponse> {
  return apiV1(`/v1/tenants/memberships/${membershipId}`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export async function v1GetTenant(): Promise<TenantMeResponse> {
  return apiV1("/v1/tenants/me");
}

export async function v1DashboardFromReturns(): Promise<{
  total: number;
  by_status: { status: string; count: number }[];
  recent: ReturnCaseResponse[];
}> {
  const cases = await v1ListReturns({ limit: 200 });
  const by_status = Object.entries(
    cases.reduce<Record<string, number>>((acc, c) => {
      acc[c.status] = (acc[c.status] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([status, count]) => ({ status, count }));
  return {
    total: cases.length,
    by_status,
    recent: cases.slice(0, 8),
  };
}
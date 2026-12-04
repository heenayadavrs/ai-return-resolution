/** Minimal OpenAPI-derived types — run `npm run generate:api` to refresh from backend. */

export type Role = "admin" | "reviewer" | "customer";

export type ReturnCaseStatus =
  | "submitted"
  | "analyzing"
  | "pending_review"
  | "approved"
  | "rejected"
  | "refunded";

export type DecisionOutcome =
  | "auto_approved"
  | "seller_fault"
  | "needs_review"
  | "fraud_review"
  | "approved"
  | "rejected";

export type ReviewAction = "approve" | "reject" | "override";

export type PolicyVersionStatus = "draft" | "published";

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface MeResponse {
  user_id: string;
  email: string;
  tenant_id: string;
  role: Role;
  customer_id: string | null;
}

export interface ReturnItemResponse {
  id: string;
  product_id: string;
  quantity: number;
}

export interface ReturnImageResponse {
  id: string;
  object_key: string;
  content_type: string;
  size_bytes: number;
  sha256: string | null;
  created_at: string;
}

export interface ReturnCaseResponse {
  id: string;
  tenant_id: string;
  customer_id: string;
  order_id: string;
  status: ReturnCaseStatus;
  version: number;
  priority: number;
  assigned_to: string | null;
  customer_reason: string;
  policy_eligible: boolean;
  analysis_unavailable: boolean;
  created_at: string;
  updated_at: string;
  items: ReturnItemResponse[];
  images: ReturnImageResponse[];
}

export interface ReviewerCommentResponse {
  id: string;
  author_user_id: string;
  body: string;
  created_at: string;
}

export interface ReviewCaseRequest {
  action: ReviewAction;
  version: number;
  comment?: string | null;
  outcome?: DecisionOutcome | null;
  explanation?: string | null;
}

export interface AssignCaseRequest {
  version: number;
  assignee_user_id?: string | null;
}

export interface CommentCreateRequest {
  body: string;
}

export interface SubmitReturnRequest {
  order_id: string;
  customer_reason: string;
  policy_eligible: boolean;
  items: { product_id: string; quantity: number }[];
  images: {
    object_key: string;
    content_type: string;
    size_bytes: number;
    sha256?: string | null;
  }[];
  priority?: number;
}

export interface PresignUploadRequest {
  content_type: string;
  size_bytes: number;
}

export interface PresignUploadResponse {
  url: string;
  object_key: string;
  headers: Record<string, string>;
}

export interface CompleteUploadResponse {
  object_key: string;
  content_type: string;
  valid: boolean;
}

export interface FraudSignalResponse {
  id: string;
  signal_type: string;
  message: string;
  severity: string;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface AuditEventResponse {
  id: string;
  event_type: string;
  actor_user_id: string | null;
  resource_type: string | null;
  resource_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface PolicyResponse {
  id: string;
  name: string;
  created_at: string;
}

export interface PolicyVersionResponse {
  id: string;
  policy_id: string;
  version: number;
  rules: Record<string, unknown>;
  thresholds: Record<string, unknown>;
  status: PolicyVersionStatus;
  published_at: string | null;
  published_by: string | null;
}

export interface PolicyDetailResponse {
  policy: PolicyResponse;
  versions: PolicyVersionResponse[];
}

export interface MembershipResponse {
  id: string;
  user_id: string;
  email: string;
  role: Role;
  created_at: string;
}

export interface TenantMeResponse {
  id: string;
  name: string;
  slug: string;
  settings: Record<string, unknown>;
  created_at: string;
}
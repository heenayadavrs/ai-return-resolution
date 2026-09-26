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

export function fileUrl(path: string): string {
  const name = path.replace(/\\/g, "/").split("/").pop() ?? "";
  if (path.includes("catalog") || path.includes("Catalog")) {
    return `${API_BASE}/files/catalog/${name}`;
  }
  return `${API_BASE}/files/evidence/${name}`;
}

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

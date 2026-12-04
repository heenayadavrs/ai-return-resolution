import { API_BASE, apiV1 } from "@/lib/api";
import type { MeResponse, Role } from "@/lib/api-client/schema";

const ACCESS_KEY = "arr_access_token";
const REFRESH_KEY = "arr_refresh_token";
const TENANT_SLUG_KEY = "arr_tenant_slug";

export type Permission =
  | "returns.submit"
  | "returns.read"
  | "returns.review"
  | "returns.override"
  | "returns.assign"
  | "policies.read"
  | "policies.write"
  | "policies.publish"
  | "refunds.create"
  | "refunds.read"
  | "audit.read"
  | "users.manage"
  | "tenants.read"
  | "dashboard.read"
  | "fraud.read";

const ROLE_PERMISSIONS: Record<Role, readonly Permission[]> = {
  admin: [
    "returns.submit",
    "returns.read",
    "returns.review",
    "returns.override",
    "returns.assign",
    "policies.read",
    "policies.write",
    "policies.publish",
    "refunds.create",
    "refunds.read",
    "audit.read",
    "users.manage",
    "tenants.read",
    "dashboard.read",
    "fraud.read",
  ],
  reviewer: [
    "returns.read",
    "returns.review",
    "returns.override",
    "returns.assign",
    "policies.read",
    "refunds.read",
    "audit.read",
    "dashboard.read",
    "fraud.read",
    "tenants.read",
  ],
  customer: [
    "returns.submit",
    "returns.read",
    "refunds.read",
    "tenants.read",
  ],
};

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

export function getTenantSlug(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TENANT_SLUG_KEY);
}

export function setTokens(
  access: string,
  refresh: string,
  tenantSlug?: string
): void {
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
  if (tenantSlug) localStorage.setItem(TENANT_SLUG_KEY, tenantSlug);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(TENANT_SLUG_KEY);
}

export function isAuthenticated(): boolean {
  return Boolean(getAccessToken());
}

export function hasPermission(role: Role | string, permission: Permission): boolean {
  const perms = ROLE_PERMISSIONS[role as Role];
  if (!perms) return false;
  return perms.includes(permission);
}

export function homePathForRole(role: Role | string): string {
  switch (role) {
    case "admin":
      return "/dashboard";
    case "reviewer":
      return "/ops";
    case "customer":
    default:
      return "/return";
  }
}

export async function fetchMe(): Promise<MeResponse> {
  return apiV1<MeResponse>("/v1/auth/me");
}

export async function login(
  email: string,
  password: string,
  tenantSlug: string
): Promise<MeResponse> {
  const res = await fetch(`${API_BASE}/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, tenant_slug: tenantSlug }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail =
      err?.error?.message ??
      (typeof err.detail === "string" ? err.detail : null) ??
      err.message ??
      "Login failed";
    throw new Error(detail);
  }
  const tokens = (await res.json()) as {
    access_token: string;
    refresh_token: string;
  };
  setTokens(tokens.access_token, tokens.refresh_token, tenantSlug);
  return fetchMe();
}

export async function logout(): Promise<void> {
  const refresh = getRefreshToken();
  if (refresh) {
    await fetch(`${API_BASE}/v1/auth/logout`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    }).catch(() => undefined);
  }
  clearTokens();
}
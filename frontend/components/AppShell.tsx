"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import type { MeResponse, Role } from "@/lib/api-client/schema";
import {
  fetchMe,
  getTenantSlug,
  hasPermission,
  isAuthenticated,
  logout,
  type Permission,
} from "@/lib/auth";

type NavItem = { href: string; label: string; permission?: Permission };

function navForRole(role: Role): NavItem[] {
  const items: NavItem[] = [];
  if (hasPermission(role, "returns.submit") || hasPermission(role, "returns.read")) {
    items.push({ href: "/return", label: "Return" });
  }
  if (hasPermission(role, "returns.read")) {
    items.push({ href: "/ops", label: "Cases", permission: "returns.read" });
  }
  if (hasPermission(role, "dashboard.read")) {
    items.push({ href: "/dashboard", label: "Dashboard", permission: "dashboard.read" });
  }
  if (hasPermission(role, "policies.read")) {
    items.push({ href: "/admin/policies", label: "Policies", permission: "policies.read" });
  }
  if (hasPermission(role, "users.manage")) {
    items.push({ href: "/admin/users", label: "Users", permission: "users.manage" });
  }
  if (hasPermission(role, "audit.read")) {
    items.push({ href: "/audit", label: "Audit", permission: "audit.read" });
  }
  return items;
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const onLogin = pathname === "/login";
  const [me, setMe] = useState<MeResponse | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((r) => r.json())
      .then((h) => setOnline(h.status === "ok"))
      .catch(() => setOnline(false));
  }, []);

  useEffect(() => {
    if (onLogin || !isAuthenticated()) {
      setMe(null);
      return;
    }
    fetchMe()
      .then(setMe)
      .catch(() => setMe(null));
  }, [onLogin, pathname]);

  async function onLogout() {
    await logout();
    setMe(null);
    router.push("/login");
  }

  if (onLogin) {
    return <>{children}</>;
  }

  const nav = me ? navForRole(me.role) : [{ href: "/return", label: "Return" }, { href: "/login", label: "Sign in" }];

  return (
    <div className="app-shell">
      <header className="app-masthead">
        <div className="brand-lockup">
          <Link href="/" className="brand-wordmark-link">
            <h1 className="brand-wordmark">
              Re<span>solve</span>
            </h1>
          </Link>
          <p className="brand-line">
            Return decisions from reason and evidence — not image mismatch alone.
          </p>
        </div>

        <div className="app-chrome">
          <nav className="nav-links" aria-label="Primary">
            {nav.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={pathname === item.href || pathname.startsWith(`${item.href}/`) ? "active" : ""}
              >
                {item.label}
              </Link>
            ))}
          </nav>

          <div className="chrome-meta">
            {me ? (
              <span className="session-pill" title="Server enforces access; UI only reflects role.">
                {me.email.split("@")[0]} · {me.role}
                {getTenantSlug() ? ` @ ${getTenantSlug()}` : ""}
              </span>
            ) : (
              <Link href="/login" className="btn btn-sm">
                Sign in
              </Link>
            )}
            {me && (
              <button type="button" className="btn btn-sm" onClick={onLogout}>
                Sign out
              </button>
            )}
            <div
              className={`system-state${online === false ? " offline" : ""}`}
              title="FastAPI and local vision model status"
            >
              {online === null ? "Checking system" : online ? "Local AI online" : "System offline"}
            </div>
          </div>
        </div>
      </header>

      <div className="workspace">{children}</div>
    </div>
  );
}
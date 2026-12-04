"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import StatePanel from "@/components/StatePanel";
import { homePathForRole, login } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const me = await login(email, password, tenantSlug);
      router.replace(homePathForRole(me.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Tenant sign-in</span>
          <h1>Welcome back</h1>
        </div>
      </div>

      <form className="ticket login-form" onSubmit={onSubmit}>
        <LoginNote />

        <div className="field">
          <label htmlFor="tenant">Tenant slug</label>
          <input
            id="tenant"
            value={tenantSlug}
            onChange={(e) => setTenantSlug(e.target.value)}
            placeholder="acme-returns"
            required
            autoComplete="organization"
          />
        </div>

        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="username"
          />
        </div>

        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoComplete="current-password"
          />
        </div>

        {error && <StatePanel kind="error" message={error} />}

        <button className="btn btn-primary" type="submit" disabled={loading}>
          {loading ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}

function LoginNote() {
  return (
    <p className="hint-block">
      Tokens are stored in this browser only. Authorization is enforced by the API — the UI hides
      controls your role cannot use.
    </p>
  );
}
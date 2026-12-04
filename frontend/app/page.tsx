"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import { fetchMe, homePathForRole, isAuthenticated } from "@/lib/auth";

export default function HomePage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [destination, setDestination] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated()) {
      setLoading(false);
      return;
    }
    fetchMe()
      .then((me) => setDestination(homePathForRole(me.role)))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load session"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <StatePanel kind="loading" />;

  if (destination) {
    return (
      <div className="landing-view">
        <StatePanel kind="empty" message="You are signed in.">
          <Link className="btn btn-primary" href={destination}>
            Go to workspace
          </Link>
        </StatePanel>
      </div>
    );
  }

  return (
    <div className="landing-view">
      {error && <StatePanel kind="error" message={error} />}
      <div className="ticket landing-panel">
        <span className="eyebrow">Resolve platform</span>
        <h2>Evidence-first return resolution</h2>
        <p>
          Sign in for tenant-scoped returns, review, and audit — or explore legacy demo flows without
          authentication.
        </p>
        <div className="landing-actions">
          <Link className="btn btn-primary" href="/login">
            Sign in
          </Link>
          <Link className="btn" href="/return">
            Legacy demo (return)
          </Link>
          <Link className="btn" href="/ops">
            Legacy demo (ops)
          </Link>
        </div>
      </div>
    </div>
  );
}
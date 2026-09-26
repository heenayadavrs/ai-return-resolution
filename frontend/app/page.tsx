"use client";

import { useEffect, useState } from "react";
import OpsPage from "./ops/page";
import ReturnPage from "./return/page";
import { API_BASE } from "@/lib/api";

export default function HomePage() {
  const [view, setView] = useState<"submit" | "queue">("submit");
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((response) => response.json())
      .then((health) => setOnline(health.status === "ok"))
      .catch(() => setOnline(false));
  }, []);

  return (
    <div className="app-shell">
      <header className="app-masthead">
        <div className="brand-lockup">
          <h1 className="brand-wordmark">
            Re<span>solve</span>
          </h1>
          <p className="brand-line">
            Return decisions from reason and evidence — not image mismatch alone.
          </p>
        </div>

        <div className="app-chrome">
          <nav className="nav-tabs" role="tablist" aria-label="Workspace view">
            <button
              type="button"
              role="tab"
              aria-selected={view === "submit"}
              className={view === "submit" ? "active" : ""}
              onClick={() => setView("submit")}
            >
              Analyze
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === "queue"}
              className={view === "queue" ? "active" : ""}
              onClick={() => setView("queue")}
            >
              Cases
            </button>
          </nav>

          <div
            className={`system-state${online === false ? " offline" : ""}`}
            title="FastAPI and local vision model status"
          >
            {online === null
              ? "Checking system"
              : online
                ? "Local AI online"
                : "System offline"}
          </div>
        </div>
      </header>

      <div className="workspace" role="tabpanel" key={view}>
        {view === "submit" ? <ReturnPage /> : <OpsPage />}
      </div>
    </div>
  );
}

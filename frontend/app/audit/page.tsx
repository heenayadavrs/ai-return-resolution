"use client";

import { useCallback, useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import { isForbidden, v1ListAuditEvents } from "@/lib/api";
import type { AuditEventResponse } from "@/lib/api-client/schema";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";

export default function AuditPage() {
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [events, setEvents] = useState<AuditEventResponse[]>([]);
  const [eventType, setEventType] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setForbidden(false);
    setError(null);
    if (!isAuthenticated()) {
      setError("Sign in to view audit events.");
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe();
      if (!hasPermission(me.role, "audit.read")) {
        setForbidden(true);
        return;
      }
      const list = await v1ListAuditEvents({
        event_type: eventType || undefined,
        limit: 100,
      });
      setEvents(list);
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Failed to load audit log");
    } finally {
      setLoading(false);
    }
  }, [eventType]);

  useEffect(() => {
    load();
  }, [load]);

  if (forbidden) return <StatePanel kind="forbidden" />;

  return (
    <div className="audit-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Compliance</span>
          <h1>Audit viewer</h1>
        </div>
      </div>

      <div className="queue-toolbar">
        <AuditFilter eventType={eventType} onChange={setEventType} onRefresh={load} />
      </div>

      {loading && <StatePanel kind="loading" />}
      {error && !loading && <StatePanel kind="error" message={error} />}
      {!loading && !error && events.length === 0 && <StatePanel kind="empty" />}

      {!loading && events.length > 0 && (
        <div className="ticket-list">
          {events.map((ev) => (
            <article key={ev.id} className="ticket audit-ticket">
              <header className="audit-row">
                <strong>{ev.event_type}</strong>
                <time>{new Date(ev.created_at).toLocaleString()}</time>
              </header>
              <p className="audit-meta">
                Actor {ev.actor_user_id ?? "system"} · {ev.resource_type ?? "—"}{" "}
                {ev.resource_id ?? ""}
              </p>
              <pre className="audit-payload">{JSON.stringify(ev.payload, null, 2)}</pre>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function AuditFilter({
  eventType,
  onChange,
  onRefresh,
}: {
  eventType: string;
  onChange: (v: string) => void;
  onRefresh: () => void;
}) {
  return (
    <>
      <div className="field">
        <label htmlFor="etype">Event type</label>
        <input
          id="etype"
          value={eventType}
          onChange={(e) => onChange(e.target.value)}
          placeholder="optional filter"
        />
      </div>
      <button type="button" className="btn" onClick={onRefresh}>
        Refresh
      </button>
    </>
  );
}
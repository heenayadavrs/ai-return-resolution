"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import {
  STATUS_LABELS,
  VERDICT_LABELS,
  Verdict,
  isForbidden,
  v1AddComment,
  v1GetReturn,
  v1ListAuditEvents,
  v1ListFraudSignals,
  v1ReviewReturn,
} from "@/lib/api";
import type {
  AuditEventResponse,
  DecisionOutcome,
  FraudSignalResponse,
  ReturnCaseResponse,
} from "@/lib/api-client/schema";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";
import type { MeResponse } from "@/lib/api-client/schema";

const OUTCOME_OPTIONS: DecisionOutcome[] = [
  "auto_approved",
  "seller_fault",
  "needs_review",
  "fraud_review",
  "approved",
  "rejected",
];

export default function OpsCaseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [caseData, setCaseData] = useState<ReturnCaseResponse | null>(null);
  const [signals, setSignals] = useState<FraudSignalResponse[]>([]);
  const [events, setEvents] = useState<AuditEventResponse[]>([]);
  const [comment, setComment] = useState("");
  const [overrideOutcome, setOverrideOutcome] = useState<DecisionOutcome>("needs_review");
  const [overrideExplanation, setOverrideExplanation] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setForbidden(false);
    setError(null);
    if (!isAuthenticated()) {
      setError("Sign in to open case detail.");
      setLoading(false);
      return;
    }
    try {
      const user = await fetchMe();
      setMe(user);
      if (!hasPermission(user.role, "returns.read")) {
        setForbidden(true);
        return;
      }
      const detail = await v1GetReturn(id);
      setCaseData(detail);
      if (hasPermission(user.role, "fraud.read")) {
        const fraud = await v1ListFraudSignals(id).catch(() => []);
        setSignals(fraud);
      }
      if (hasPermission(user.role, "audit.read")) {
        const audit = await v1ListAuditEvents({ resource_id: id, limit: 50 }).catch(
          () => []
        );
        setEvents(audit);
      }
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Failed to load case");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const canReview = Boolean(me && hasPermission(me.role, "returns.review"));
  const canOverride = Boolean(me && hasPermission(me.role, "returns.override"));
  const canComment = Boolean(me && hasPermission(me.role, "returns.read"));

  async function runReview(action: "approve" | "reject" | "override") {
    if (!caseData || !canReview) return;
    if (action === "override" && !canOverride) return;
    setBusy(true);
    setError(null);
    try {
      await v1ReviewReturn(caseData.id, {
        action,
        version: caseData.version,
        comment: action === "override" ? overrideExplanation : comment || null,
        outcome: action === "override" ? overrideOutcome : null,
        explanation: action === "override" ? overrideExplanation : null,
      });
      setComment("");
      setOverrideExplanation("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Review action failed");
    } finally {
      setBusy(false);
    }
  }

  async function onAddComment() {
    if (!caseData || !comment.trim()) return;
    setBusy(true);
    try {
      await v1AddComment(caseData.id, { body: comment.trim() });
      setComment("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comment failed");
    } finally {
      setBusy(false);
    }
  }

  function explanationFromAudit(): string {
    for (const ev of events) {
      const text = ev.payload?.explanation;
      if (typeof text === "string" && text.trim()) return text;
    }
    if (caseData?.analysis_unavailable) {
      return "Analysis is still pending or could not be completed for this evidence set.";
    }
    return "No automated explanation is attached to this case response yet. Check audit history or open the evidence review.";
  }

  if (loading) return <StatePanel kind="loading" />;
  if (forbidden) return <StatePanel kind="forbidden" />;
  if (error && !caseData) {
    return (
      <StatePanel kind="error" message={error}>
        <Link className="btn" href="/login">
          Sign in
        </Link>
      </StatePanel>
    );
  }
  if (!caseData) return <StatePanel kind="empty" message="Case not found." />;

  return (
    <div className="case-detail-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Case detail</span>
          <h1>#{caseData.id.slice(0, 8)}</h1>
        </div>
        <Link className="btn btn-sm" href="/ops">
          Back to queue
        </Link>
      </div>

      {error && <StatePanel kind="error" message={error} />}

      <article className="ticket case-ticket detail-ticket">
        <StatusStamp status={caseData.status} />
        <p className="explanation">{explanationFromAudit()}</p>
        <div className="decision-meta">
          <span>Status: {STATUS_LABELS[caseData.status] ?? caseData.status}</span>
          <span>Version: {caseData.version}</span>
          <span>Policy: {caseData.policy_eligible ? "eligible" : "ineligible"}</span>
        </div>

        <div className="detail-grid">
          <section>
            <h3 className="detail-heading">Evidence images</h3>
            {caseData.images.length === 0 ? (
              <p className="hint-block">No images on file.</p>
            ) : (
              <ul className="image-list">
                {caseData.images.map((img) => (
                  <li key={img.id}>
                    <code>{img.object_key}</code>
                    <span>
                      {img.content_type} · {img.size_bytes} bytes
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="detail-heading">Neutral fraud hints</h3>
            <p className="hint-block">
              Signals support review — they are not proof of customer fraud.
            </p>
            {signals.length === 0 ? (
              <p className="hint-block">No signals returned for this case.</p>
            ) : (
              <ul className="signal-list">
                {signals.map((s) => (
                  <li key={s.id}>
                    <strong>{s.signal_type}</strong> ({s.severity}) — {s.message}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <section>
          <h3 className="detail-heading">History (audit)</h3>
          {events.length === 0 ? (
            <p className="hint-block">No audit events visible for this case.</p>
          ) : (
            <ul className="timeline">
              {events.map((ev) => (
                <li key={ev.id}>
                  <time>{new Date(ev.created_at).toLocaleString()}</time>
                  <span>{ev.event_type}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {canComment && (
          <section className="override-panel">
            <strong>Comments</strong>
            <CommentField
              id="comment"
              label="Note"
              value={comment}
              onChange={setComment}
              placeholder="Add reviewer context (stored via API when permitted)"
            />
            <button
              type="button"
              className="btn"
              disabled={busy || !comment.trim()}
              onClick={onAddComment}
            >
              Add comment
            </button>
          </section>
        )}

        {canReview && (
          <section className="override-panel">
            <strong>Reviewer actions</strong>
            <p className="hint-block">Buttons are hidden without permission; server enforces access.</p>
            <div className="review-actions">
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={() => runReview("approve")}
              >
                Approve
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => runReview("reject")}
              >
                Reject
              </button>
            </div>
            {canOverride && (
              <div className="override-row">
                <div className="field">
                  <label htmlFor="outcome">Override outcome</label>
                  <select
                    id="outcome"
                    value={overrideOutcome}
                    onChange={(e) =>
                      setOverrideOutcome(e.target.value as DecisionOutcome)
                    }
                  >
                    {OUTCOME_OPTIONS.map((o) => (
                      <option key={o} value={o}>
                        {VERDICT_LABELS[o as Verdict] ?? o}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="override-reason">Override explanation</label>
                  <input
                    id="override-reason"
                    value={overrideExplanation}
                    onChange={(e) => setOverrideExplanation(e.target.value)}
                    placeholder="Required for override"
                  />
                </div>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy || !overrideExplanation.trim()}
                  onClick={() => runReview("override")}
                >
                  Override
                </button>
              </div>
            )}
          </section>
        )}
      </article>
    </div>
  );
}

function StatusStamp({ status }: { status: string }) {
  return (
    <div className="verdict-stamp" style={{ color: "var(--review)" }}>
      {STATUS_LABELS[status] ?? status}
    </div>
  );
}

function CommentField(props: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={props.id}>{props.label}</label>
      <input
        id={props.id}
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        placeholder={props.placeholder}
      />
    </div>
  );
}
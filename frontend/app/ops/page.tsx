"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import {
  CustomerReason,
  REASON_LABELS,
  ReturnCase,
  STATUS_LABELS,
  VERDICT_LABELS,
  Verdict,
  fetchReturns,
  fileUrl,
  isForbidden,
  reviewReturn,
  v1AssignReturn,
  v1ListReturns,
} from "@/lib/api";
import type { ReturnCaseResponse } from "@/lib/api-client/schema";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";
import type { MeResponse } from "@/lib/api-client/schema";

const VERDICT_COLOR: Record<Verdict, string> = {
  auto_approved: "var(--approved)",
  seller_fault: "var(--seller)",
  needs_review: "var(--review)",
  fraud_review: "var(--fraud)",
};

const STATUS_COLOR: Record<string, string> = {
  submitted: "var(--review)",
  analyzing: "var(--review)",
  pending_review: "var(--review)",
  approved: "var(--approved)",
  rejected: "var(--fraud)",
  refunded: "var(--seller)",
};

export default function OpsPage() {
  const [mode, setMode] = useState<"v1" | "legacy" | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [legacyCases, setLegacyCases] = useState<ReturnCase[]>([]);
  const [v1Cases, setV1Cases] = useState<ReturnCaseResponse[]>([]);
  const [verdictFilter, setVerdictFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [reasonFilter, setReasonFilter] = useState("");
  const [reviewQueue, setReviewQueue] = useState(true);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [overrideVerdict, setOverrideVerdict] = useState<Verdict>("needs_review");
  const [overrideReason, setOverrideReason] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setForbidden(false);
    setError(null);
    try {
      const signedIn = isAuthenticated();
      setMode(signedIn ? "v1" : "legacy");
      if (signedIn) {
        const user = await fetchMe();
        setMe(user);
        if (!hasPermission(user.role, "returns.read")) {
          setForbidden(true);
          return;
        }
        const list = await v1ListReturns({
          status: statusFilter || undefined,
          review_queue: reviewQueue,
        });
        setV1Cases(list);
      } else {
        const list = await fetchReturns({
          verdict: verdictFilter || undefined,
          reason: reasonFilter || undefined,
          include_auto_approved: verdictFilter === "auto_approved",
        });
        setLegacyCases(list);
      }
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Failed to load queue");
    } finally {
      setLoading(false);
    }
  }, [verdictFilter, reasonFilter, statusFilter, reviewQueue]);

  useEffect(() => {
    load();
  }, [load]);

  async function onLegacyOverride(returnId: string) {
    if (!overrideReason.trim()) {
      setError("Reviewer reason is required");
      return;
    }
    setBusy(true);
    try {
      await reviewReturn(returnId, overrideVerdict, overrideReason.trim());
      setOverrideReason("");
      setExpanded(null);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Override failed");
    } finally {
      setBusy(false);
    }
  }

  async function onAssign(caseId: string, version: number) {
    if (!me || !hasPermission(me.role, "returns.assign")) return;
    setBusy(true);
    try {
      await v1AssignReturn(caseId, {
        version,
        assignee_user_id: assigneeId.trim() || me.user_id,
      });
      setAssigneeId("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Assign failed");
    } finally {
      setBusy(false);
    }
  }

  const canReview = Boolean(me && hasPermission(me.role, "returns.review"));
  const canAssign = Boolean(me && hasPermission(me.role, "returns.assign"));
  const caseCount = mode === "v1" ? v1Cases.length : legacyCases.length;

  return (
    <div className="queue-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Operations</span>
          <h1>Case queue</h1>
        </div>
      </div>

      {mode === "legacy" && (
        <div className="legacy-banner" role="note">
          <strong>Legacy mode</strong> — demo queue via <code>/api/returns</code>.{" "}
          <Link href="/login">Sign in</Link> for tenant review tools.
        </div>
      )}

      <div className="queue-toolbar">
        <strong>{caseCount} cases</strong>
        {mode === "v1" ? (
          <>
            <div className="field">
              <label htmlFor="status">Status</label>
              <select
                id="status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All statuses</option>
                {Object.entries(STATUS_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <label className="check-inline">
              <input
                type="checkbox"
                checked={reviewQueue}
                onChange={(e) => setReviewQueue(e.target.checked)}
              />
              Review queue only
            </label>
          </>
        ) : (
          <>
            <div className="field">
              <label htmlFor="verdict">Status</label>
              <select
                id="verdict"
                value={verdictFilter}
                onChange={(e) => setVerdictFilter(e.target.value)}
              >
                <option value="">Open queue</option>
                {(Object.keys(VERDICT_LABELS) as Verdict[]).map((v) => (
                  <option key={v} value={v}>
                    {VERDICT_LABELS[v]}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="reason">Reason</label>
              <select
                id="reason"
                value={reasonFilter}
                onChange={(e) => setReasonFilter(e.target.value)}
              >
                <option value="">All reasons</option>
                {(Object.keys(REASON_LABELS) as CustomerReason[]).map((r) => (
                  <option key={r} value={r}>
                    {REASON_LABELS[r]}
                  </option>
                ))}
              </select>
            </div>
          </>
        )}
      </div>

      {loading && <StatePanel kind="loading" />}
      {forbidden && <StatePanel kind="forbidden" />}
      {error && !forbidden && <StatePanel kind="error" message={error} />}

      {!loading && !forbidden && caseCount === 0 && (
        <StatePanel kind="empty" message="No cases in the current filter." />
      )}

      <div className="ticket-list">
        {mode === "legacy" &&
          legacyCases.map((c) => {
            const open = expanded === c.return_id;
            const accent = VERDICT_COLOR[c.verdict];
            return (
              <article
                key={c.return_id}
                className="ticket case-ticket"
                style={{ ["--ticket-accent" as string]: accent }}
              >
                <button
                  type="button"
                  className="case-summary"
                  onClick={() => setExpanded(open ? null : c.return_id)}
                  aria-expanded={open}
                >
                  <div className="case-meta">
                    <strong>#{c.order_id}</strong>
                    <span className="sku">{c.sku}</span>
                    <span className="reason">{REASON_LABELS[c.customer_reason]}</span>
                  </div>
                  <span className="case-verdict" title={VERDICT_LABELS[c.verdict]}>
                    {VERDICT_LABELS[c.verdict]}
                  </span>
                </button>

                <div className="case-scores">
                  <span className="score-pill">
                    Match <strong>{c.similarity_score.toFixed(2)}</strong>
                  </span>
                  <span className="score-pill">
                    Damage <strong>{c.damage_score.toFixed(2)}</strong>
                  </span>
                </div>

                {open && (
                  <div className="case-body">
                    <p className="explanation">{c.explanation}</p>
                    <div className="decision-meta">
                      <span>Policy: {c.policy_eligible ? "eligible" : "ineligible"}</span>
                      <span>Rule: {c.rule_id}</span>
                    </div>
                    <div className="evidence-pair">
                      <figure>
                        <figcaption>Catalog reference</figcaption>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={`${process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000"}/files/catalog/${c.sku}.jpg`}
                          alt={`Catalog ${c.sku}`}
                        />
                      </figure>
                      <figure>
                        <figcaption>Submitted evidence</figcaption>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={fileUrl(c.image_path)} alt="Submitted evidence" />
                      </figure>
                    </div>

                    {c.reviewer_action && (
                      <p className="prior-override">
                        Prior override → {c.reviewer_action}: {c.reviewer_reason}
                      </p>
                    )}

                    <div className="override-panel">
                      <strong>Record reviewer decision</strong>
                      <div className="override-row">
                        <div className="field">
                          <label htmlFor={`action-${c.return_id}`}>Outcome</label>
                          <select
                            id={`action-${c.return_id}`}
                            value={overrideVerdict}
                            onChange={(e) =>
                              setOverrideVerdict(e.target.value as Verdict)
                            }
                          >
                            {(Object.keys(VERDICT_LABELS) as Verdict[]).map((v) => (
                              <option key={v} value={v}>
                                {VERDICT_LABELS[v]}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor={`reason-${c.return_id}`}>Reason (required)</label>
                          <input
                            id={`reason-${c.return_id}`}
                            value={overrideReason}
                            onChange={(e) => setOverrideReason(e.target.value)}
                            placeholder="Why are you changing the route?"
                            required
                          />
                        </div>
                        <button
                          className="btn btn-primary"
                          type="button"
                          disabled={busy}
                          onClick={() => onLegacyOverride(c.return_id)}
                        >
                          Save
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </article>
            );
          })}

        {mode === "v1" &&
          v1Cases.map((c) => {
            const open = expanded === c.id;
            const accent = STATUS_COLOR[c.status] ?? "var(--review)";
            return (
              <article
                key={c.id}
                className="ticket case-ticket"
                style={{ ["--ticket-accent" as string]: accent }}
              >
                <button
                  type="button"
                  className="case-summary"
                  onClick={() => setExpanded(open ? null : c.id)}
                  aria-expanded={open}
                >
                  <div className="case-meta">
                    <strong>#{c.order_id.slice(0, 8)}</strong>
                    <span className="sku">v{c.version}</span>
                    <span className="reason">
                      {REASON_LABELS[c.customer_reason as CustomerReason] ?? c.customer_reason}
                    </span>
                  </div>
                  <span className="case-verdict">
                    {STATUS_LABELS[c.status] ?? c.status}
                  </span>
                </button>

                <div className="case-scores">
                  <span className="score-pill">
                    Priority <strong>{c.priority}</strong>
                  </span>
                  <span className="score-pill">
                    Items <strong>{c.items.length}</strong>
                  </span>
                </div>

                {open && (
                  <div className="case-body">
                    <p className="explanation">
                      Assigned to {c.assigned_to ? c.assigned_to.slice(0, 8) : "unassigned"}
                    </p>
                    <div className="case-actions-row">
                      <Link className="btn" href={`/ops/${c.id}`}>
                        Open case detail
                      </Link>
                      {canAssign && (
                        <div className="assign-inline">
                          <input
                            placeholder="Assignee user UUID (optional)"
                            value={assigneeId}
                            onChange={(e) => setAssigneeId(e.target.value)}
                          />
                          <button
                            type="button"
                            className="btn btn-primary"
                            disabled={busy}
                            onClick={() => onAssign(c.id, c.version)}
                          >
                            Assign
                          </button>
                        </div>
                      )}
                    </div>
                    {!canReview && (
                      <p className="hint-block">Review actions are hidden for your role.</p>
                    )}
                  </div>
                )}
              </article>
            );
          })}
      </div>
    </div>
  );
}
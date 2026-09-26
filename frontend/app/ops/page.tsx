"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CustomerReason,
  REASON_LABELS,
  ReturnCase,
  VERDICT_LABELS,
  Verdict,
  fetchReturns,
  fileUrl,
  reviewReturn,
} from "@/lib/api";

const VERDICT_COLOR: Record<Verdict, string> = {
  auto_approved: "var(--approved)",
  seller_fault: "var(--seller)",
  needs_review: "var(--review)",
  fraud_review: "var(--fraud)",
};

export default function OpsPage() {
  const [cases, setCases] = useState<ReturnCase[]>([]);
  const [verdictFilter, setVerdictFilter] = useState<string>("");
  const [reasonFilter, setReasonFilter] = useState<string>("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [overrideVerdict, setOverrideVerdict] = useState<Verdict>("needs_review");
  const [overrideReason, setOverrideReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const list = await fetchReturns({
        verdict: verdictFilter || undefined,
        reason: reasonFilter || undefined,
        include_auto_approved: Boolean(verdictFilter === "auto_approved"),
      });
      setCases(list);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load queue");
    }
  }, [verdictFilter, reasonFilter]);

  useEffect(() => {
    load();
  }, [load]);

  async function onOverride(returnId: string) {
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

  return (
    <div className="queue-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Operations</span>
          <h1>Case queue</h1>
        </div>
      </div>

      <div className="queue-toolbar">
        <strong>{cases.length} open cases</strong>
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
      </div>

      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      <div className="ticket-list">
        {cases.length === 0 && (
          <p className="empty-queue">No cases in the current filter.</p>
        )}
        {cases.map((c) => {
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
                        <label htmlFor={`reason-${c.return_id}`}>
                          Reason (required)
                        </label>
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
                        onClick={() => onOverride(c.return_id)}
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
      </div>
    </div>
  );
}

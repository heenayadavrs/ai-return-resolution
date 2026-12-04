"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import { isForbidden, REASON_LABELS, STATUS_LABELS, v1GetReturn, type CustomerReason } from "@/lib/api";
import type { ReturnCaseResponse } from "@/lib/api-client/schema";
import { fetchMe, isAuthenticated } from "@/lib/auth";

export default function ReturnStatusPage() {
  const { id } = useParams<{ id: string }>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [caseData, setCaseData] = useState<ReturnCaseResponse | null>(null);

  useEffect(() => {
    if (!isAuthenticated()) {
      setLoading(false);
      setError("Sign in to view case status.");
      return;
    }
    fetchMe().catch(() => undefined);
    v1GetReturn(id)
      .then(setCaseData)
      .catch((e) => {
        if (isForbidden(e)) setForbidden(true);
        else setError(e instanceof Error ? e.message : "Failed to load case");
      })
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <StatePanel kind="loading" />;
  if (forbidden) return <StatePanel kind="forbidden" />;
  if (error) {
    return (
      <div className="status-view">
        <StatePanel kind="error" message={error}>
          <Link className="btn" href="/login">
            Sign in
          </Link>
        </StatePanel>
      </div>
    );
  }
  if (!caseData) return <StatePanel kind="empty" message="Case not found." />;

  return (
    <div className="status-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Your return</span>
          <h1>Case {caseData.id.slice(0, 8)}</h1>
        </div>
        <span className="step-indicator">
          {STATUS_LABELS[caseData.status] ?? caseData.status}
        </span>
      </div>

      <article className="ticket status-ticket">
        <p>
          <strong>Order</strong> {caseData.order_id}
        </p>
        <p>
          <strong>Reason</strong>{" "}
          {REASON_LABELS[caseData.customer_reason as CustomerReason] ?? caseData.customer_reason}
        </p>
        <p>
          <strong>Policy eligible</strong> {caseData.policy_eligible ? "Yes" : "No"}
        </p>
        <p>
          <strong>Updated</strong> {new Date(caseData.updated_at).toLocaleString()}
        </p>
        {caseData.analysis_unavailable && (
          <p className="hint-block">
            Automated analysis is still processing or unavailable. A reviewer may follow up.
          </p>
        )}
        <Link className="btn" href="/return">
          Submit another return
        </Link>
      </article>
    </div>
  );
}
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import StatePanel from "@/components/StatePanel";
import {
  CatalogItem,
  CustomerReason,
  REASON_LABELS,
  ReturnCase,
  STATUS_LABELS,
  VERDICT_LABELS,
  Verdict,
  fetchCatalog,
  submitReturn,
  uploadEvidenceFile,
  v1SubmitReturn,
} from "@/lib/api";
import type { ReturnCaseResponse } from "@/lib/api-client/schema";
import { hasPermission, isAuthenticated, fetchMe } from "@/lib/auth";
import type { MeResponse } from "@/lib/api-client/schema";

const VERDICT_COLOR: Record<Verdict, string> = {
  auto_approved: "var(--approved)",
  seller_fault: "var(--seller)",
  needs_review: "var(--review)",
  fraud_review: "var(--fraud)",
};

const DEMO_PRODUCT_ID =
  process.env.NEXT_PUBLIC_DEMO_PRODUCT_ID ??
  "00000000-0000-4000-8000-000000000001";

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value
  );
}

export default function ReturnPage() {
  const router = useRouter();
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [sku, setSku] = useState("");
  const [reason, setReason] = useState<CustomerReason>("doesnt_fit");
  const [orderId, setOrderId] = useState("");
  const [policyEligible, setPolicyEligible] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReturnCase | null>(null);
  const [v1Result, setV1Result] = useState<ReturnCaseResponse | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const signedIn = isAuthenticated();
    setAuthed(signedIn);
    if (signedIn) {
      fetchMe()
        .then(setMe)
        .catch(() => setMe(null));
    }
  }, []);

  useEffect(() => {
    if (authed) return;
    fetchCatalog()
      .then((items) => {
        setCatalog(items);
        if (items[0]) setSku(items[0].sku);
        if (!orderId) setOrderId("ORD-10482");
      })
      .catch((e) => setError(e.message));
  }, [authed, orderId]);

  function onFile(f: File | null) {
    setFile(f);
    setResult(null);
    setV1Result(null);
    if (f) {
      setPreview(URL.createObjectURL(f));
    } else {
      setPreview(null);
    }
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    setV1Result(null);

    try {
      if (authed && me && hasPermission(me.role, "returns.submit")) {
        if (!isUuid(orderId)) {
          throw new Error("Order ID must be a UUID for tenant returns.");
        }
        const uploaded = await uploadEvidenceFile(file);
        const res = await v1SubmitReturn({
          order_id: orderId,
          customer_reason: REASON_LABELS[reason] ?? reason,
          policy_eligible: policyEligible,
          items: [{ product_id: DEMO_PRODUCT_ID, quantity: 1 }],
          images: [
            {
              object_key: uploaded.object_key,
              content_type: uploaded.content_type,
              size_bytes: uploaded.size_bytes,
            },
          ],
        });
        setV1Result(res);
        router.push(`/return/status/${res.id}`);
        return;
      }

      if (!sku) return;
      const image_base64 = await fileToBase64(file);
      const res = await submitReturn({
        order_id: orderId || "ORD-10482",
        sku,
        reason,
        image_base64,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      setLoading(false);
    }
  }

  const showLegacy = authed === false;
  const canSubmitV1 = Boolean(me && hasPermission(me.role, "returns.submit"));
  const sessionLoading = authed === null || (authed && me === null);

  return (
    <div className={`return-flow${result || v1Result ? " has-result" : ""}`}>
      {sessionLoading && <StatePanel kind="loading" />}

      {showLegacy && (
        <div className="legacy-banner" role="note">
          <strong>Legacy mode</strong> — using unauthenticated <code>/api/returns</code> demo.{" "}
          <Link href="/login">Sign in</Link> for tenant-scoped <code>/v1</code> returns.
        </div>
      )}

      {authed && !canSubmitV1 && (
        <StatePanel
          kind="forbidden"
          message="Your role cannot submit returns. Browse cases or sign in with a customer account."
        />
      )}

      {!sessionLoading && (showLegacy || canSubmitV1) && (
        <form onSubmit={onSubmit} className="ticket analyze-form">
          <div className="section-heading">
            <div>
              <span className="eyebrow">New analysis</span>
              <h1>Evaluate a return</h1>
            </div>
            <span className="step-indicator">01 / Evidence</span>
          </div>

          <div className="form-grid">
            <div className="field">
              <label htmlFor="order">Order</label>
              <input
                id="order"
                value={orderId}
                onChange={(e) => setOrderId(e.target.value)}
                placeholder={authed ? "Order UUID" : "ORD-10482"}
                required
              />
            </div>

            {showLegacy ? (
              <>
                <div className="field">
                  <label htmlFor="sku">Product</label>
                  <select
                    id="sku"
                    value={sku}
                    onChange={(e) => setSku(e.target.value)}
                    required
                  >
                    {catalog.map((c) => (
                      <option key={c.sku} value={c.sku}>
                        {c.name} · {c.sku}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="reason">Reason</label>
                  <select
                    id="reason"
                    value={reason}
                    onChange={(e) => setReason(e.target.value as CustomerReason)}
                  >
                    {(Object.keys(REASON_LABELS) as CustomerReason[]).map((r) => (
                      <option key={r} value={r}>
                        {REASON_LABELS[r]}
                      </option>
                    ))}
                  </select>
                </div>
              </>
            ) : (
              <>
                <div className="field">
                  <label htmlFor="reason-v1">Reason</label>
                  <select
                    id="reason-v1"
                    value={reason}
                    onChange={(e) => setReason(e.target.value as CustomerReason)}
                  >
                    {(Object.keys(REASON_LABELS) as CustomerReason[]).map((r) => (
                      <option key={r} value={r}>
                        {REASON_LABELS[r]}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field field-check">
                  <label htmlFor="policy">
                    <input
                      id="policy"
                      type="checkbox"
                      checked={policyEligible}
                      onChange={(e) => setPolicyEligible(e.target.checked)}
                    />
                    Policy eligible
                  </label>
                </div>
              </>
            )}
          </div>

          <div className="field">
            <label>Photo evidence</label>
            <div
              className={`dropzone${dragOver ? " active" : ""}`}
              role="button"
              tabIndex={0}
              onClick={() => inputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") inputRef.current?.click();
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                const f = e.dataTransfer.files?.[0];
                if (f) onFile(f);
              }}
            >
              {preview ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="Evidence preview" />
              ) : (
                <>
                  <p>Drop a photo or browse</p>
                  <p className="hint">JPEG, PNG, or WebP</p>
                </>
              )}
              <input
                ref={inputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                hidden
                onChange={(e) => onFile(e.target.files?.[0] ?? null)}
              />
            </div>
          </div>

          {error && (
            <p role="alert" className="alert">
              {error}
            </p>
          )}

          <button className="btn btn-primary" type="submit" disabled={!file || loading}>
            {loading ? "Analyzing…" : authed ? "Submit return" : "Analyze return"}
          </button>
        </form>
      )}

      {result && (
        <section className="ticket result-panel" aria-live="polite">
          <span className="eyebrow">Resolution</span>
          <div
            key={result.return_id}
            className="verdict-stamp"
            style={{ color: VERDICT_COLOR[result.verdict] }}
          >
            {VERDICT_LABELS[result.verdict]}
          </div>
          <p className="explanation">{result.explanation}</p>
          <div className="score-row">
            <span className="score-pill">
              Match <strong>{result.similarity_score.toFixed(2)}</strong>
            </span>
            <span className="score-pill">
              Damage <strong>{result.damage_score.toFixed(2)}</strong>
            </span>
          </div>
          <details className="decision-details">
            <summary>Decision details</summary>
            <span>Policy: {result.policy_eligible ? "eligible" : "ineligible"}</span>
            <span>Rule: {result.rule_id}</span>
          </details>
        </section>
      )}

      {v1Result && !result && (
        <section className="ticket result-panel" aria-live="polite">
          <span className="eyebrow">Submitted</span>
          <div className="verdict-stamp" style={{ color: "var(--review)" }}>
            {STATUS_LABELS[v1Result.status] ?? v1Result.status}
          </div>
          <p className="explanation">Return recorded for tenant processing.</p>
          <Link className="btn" href={`/return/status/${v1Result.id}`}>
            Track status
          </Link>
        </section>
      )}
    </div>
  );
}
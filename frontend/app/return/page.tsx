"use client";

import { useEffect, useRef, useState } from "react";
import {
  CatalogItem,
  CustomerReason,
  REASON_LABELS,
  ReturnCase,
  VERDICT_LABELS,
  Verdict,
  fetchCatalog,
  submitReturn,
} from "@/lib/api";

const VERDICT_COLOR: Record<Verdict, string> = {
  auto_approved: "var(--approved)",
  seller_fault: "var(--seller)",
  needs_review: "var(--review)",
  fraud_review: "var(--fraud)",
};

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export default function ReturnPage() {
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [sku, setSku] = useState("");
  const [reason, setReason] = useState<CustomerReason>("doesnt_fit");
  const [orderId, setOrderId] = useState("ORD-10482");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReturnCase | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetchCatalog()
      .then((items) => {
        setCatalog(items);
        if (items[0]) setSku(items[0].sku);
      })
      .catch((e) => setError(e.message));
  }, []);

  function onFile(f: File | null) {
    setFile(f);
    setResult(null);
    if (f) {
      const url = URL.createObjectURL(f);
      setPreview(url);
    } else {
      setPreview(null);
    }
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file || !sku) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const image_base64 = await fileToBase64(file);
      const res = await submitReturn({
        order_id: orderId,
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

  return (
    <div className={`return-flow${result ? " has-result" : ""}`}>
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
              required
            />
          </div>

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
          {loading ? "Analyzing…" : "Analyze return"}
        </button>
      </form>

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
    </div>
  );
}

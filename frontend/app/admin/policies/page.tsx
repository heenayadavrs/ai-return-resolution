"use client";

import { useCallback, useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import {
  isForbidden,
  v1CreatePolicy,
  v1CreatePolicyVersion,
  v1GetPolicy,
  v1ListPolicies,
  v1PublishPolicyVersion,
} from "@/lib/api";
import type { PolicyDetailResponse, PolicyResponse } from "@/lib/api-client/schema";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";
import type { Role } from "@/lib/api-client/schema";

export default function AdminPoliciesPage() {
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [role, setRole] = useState<Role | null>(null);
  const [policies, setPolicies] = useState<PolicyResponse[]>([]);
  const [selected, setSelected] = useState<PolicyDetailResponse | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);

  const canWrite = role ? hasPermission(role, "policies.write") : false;
  const canPublish = role ? hasPermission(role, "policies.publish") : false;

  const load = useCallback(async () => {
    setLoading(true);
    setForbidden(false);
    setError(null);
    if (!isAuthenticated()) {
      setError("Sign in to manage policies.");
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe();
      setRole(me.role);
      if (!hasPermission(me.role, "policies.read")) {
        setForbidden(true);
        return;
      }
      const list = await v1ListPolicies();
      setPolicies(list);
      if (list[0]) {
        setSelected(await v1GetPolicy(list[0].id));
      } else {
        setSelected(null);
      }
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Failed to load policies");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onCreatePolicy(e: React.FormEvent) {
    e.preventDefault();
    if (!canWrite) return;
    setBusy(true);
    try {
      await v1CreatePolicy(newName.trim());
      setNewName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDraftVersion() {
    if (!selected || !canWrite) return;
    setBusy(true);
    try {
      await v1CreatePolicyVersion(selected.policy.id);
      setSelected(await v1GetPolicy(selected.policy.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Draft failed");
    } finally {
      setBusy(false);
    }
  }

  async function onPublish(versionId: string) {
    if (!canPublish) return;
    setBusy(true);
    try {
      await v1PublishPolicyVersion(versionId);
      if (selected) setSelected(await v1GetPolicy(selected.policy.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Publish failed");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <StatePanel kind="loading" />;
  if (forbidden) return <StatePanel kind="forbidden" />;
  if (error && policies.length === 0) return <StatePanel kind="error" message={error} />;

  return (
    <div className="admin-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Administration</span>
          <h1>Policies</h1>
        </div>
      </div>

      {error && <StatePanel kind="error" message={error} />}

      <div className="admin-split">
        <section className="ticket admin-list">
          <strong>Policy list</strong>
          {policies.length === 0 ? (
            <StatePanel kind="empty" message="No policies yet." />
          ) : (
            <ul>
              {policies.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    className="linkish"
                    onClick={async () => setSelected(await v1GetPolicy(p.id))}
                  >
                    {p.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="ticket admin-detail">
          {selected ? (
            <>
              <h2>{selected.policy.name}</h2>
              <p className="hint-block">
                Draft and publish versions. UI hiding is not security — API enforces permissions.
              </p>
              <ul className="version-list">
                {selected.versions.map((v) => (
                  <li key={v.id}>
                    <span>
                      v{v.version} · {v.status}
                    </span>
                    {v.status === "draft" && canPublish && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busy}
                        onClick={() => onPublish(v.id)}
                      >
                        Publish
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              {canWrite && (
                <button type="button" className="btn" disabled={busy} onClick={onDraftVersion}>
                  New draft version
                </button>
              )}
            </>
          ) : (
            <StatePanel kind="empty" message="Select or create a policy." />
          )}
        </section>
      </div>

      {canWrite && (
        <form className="ticket inline-form" onSubmit={onCreatePolicy}>
          <div className="field">
            <label htmlFor="policy-name">New policy name</label>
            <input
              id="policy-name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              required
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={busy}>
            Create policy
          </button>
        </form>
      )}
    </div>
  );
}
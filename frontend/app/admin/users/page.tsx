"use client";

import { useCallback, useEffect, useState } from "react";
import StatePanel from "@/components/StatePanel";
import { isForbidden, v1ListMemberships, v1UpdateMembershipRole } from "@/lib/api";
import type { MembershipResponse, Role } from "@/lib/api-client/schema";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";

const ROLES: Role[] = ["admin", "reviewer", "customer"];

export default function AdminUsersPage() {
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [canManage, setCanManage] = useState(false);
  const [members, setMembers] = useState<MembershipResponse[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setForbidden(false);
    setError(null);
    if (!isAuthenticated()) {
      setError("Sign in to view memberships.");
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe();
      setCanManage(hasPermission(me.role, "users.manage"));
      if (!hasPermission(me.role, "tenants.read") && !hasPermission(me.role, "users.manage")) {
        setForbidden(true);
        return;
      }
      const list = await v1ListMemberships();
      setMembers(list);
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onRoleChange(membershipId: string, role: Role) {
    if (!canManage) return;
    setBusyId(membershipId);
    try {
      await v1UpdateMembershipRole(membershipId, role);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Role update failed");
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <StatePanel kind="loading" />;
  if (forbidden) return <StatePanel kind="forbidden" />;
  if (error && members.length === 0) return <StatePanel kind="error" message={error} />;

  return (
    <div className="admin-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Administration</span>
          <h1>Memberships</h1>
        </div>
      </div>

      {error && <StatePanel kind="error" message={error} />}

      {members.length === 0 ? (
        <StatePanel kind="empty" />
      ) : (
        <div className="ticket membership-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Email</th>
                <th>Role</th>
                <th>Joined</th>
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.id}>
                  <td>{m.email}</td>
                  <td>
                    {canManage ? (
                      <select
                        value={m.role}
                        disabled={busyId === m.id}
                        onChange={(e) => onRoleChange(m.id, e.target.value as Role)}
                        aria-label={`Role for ${m.email}`}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    ) : (
                      m.role
                    )}
                  </td>
                  <td>{new Date(m.created_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!canManage && (
            <p className="hint-block">Role changes require users.manage — shown read-only here.</p>
          )}
        </div>
      )}
    </div>
  );
}
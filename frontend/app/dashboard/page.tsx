"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import StatePanel from "@/components/StatePanel";
import {
  STATUS_LABELS,
  VERDICT_LABELS,
  fetchDashboard,
  isForbidden,
  v1DashboardFromReturns,
} from "@/lib/api";
import { fetchMe, hasPermission, isAuthenticated } from "@/lib/auth";

type ChartRow = { name: string; count: number };

export default function DashboardPage() {
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [chartData, setChartData] = useState<ChartRow[]>([]);
  const [total, setTotal] = useState(0);
  const [legacy, setLegacy] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setForbidden(false);
      setError(null);
      try {
        if (isAuthenticated()) {
          const me = await fetchMe();
          if (!hasPermission(me.role, "dashboard.read")) {
            setForbidden(true);
            return;
          }
          const stats = await v1DashboardFromReturns();
          setChartData(
            stats.by_status.map((r) => ({
              name: STATUS_LABELS[r.status] ?? r.status,
              count: r.count,
            }))
          );
          setTotal(stats.total);
        } else {
          setLegacy(true);
          const stats = await fetchDashboard();
          setChartData(
            stats.by_verdict.map((r) => ({
              name: VERDICT_LABELS[r.verdict as keyof typeof VERDICT_LABELS] ?? r.verdict,
              count: r.count,
            }))
          );
          setTotal(stats.total);
        }
      } catch (e) {
        if (isForbidden(e)) setForbidden(true);
        else setError(e instanceof Error ? e.message : "Dashboard unavailable");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) return <StatePanel kind="loading" />;
  if (forbidden) return <StatePanel kind="forbidden" />;
  if (error) return <StatePanel kind="error" message={error} />;

  return (
    <div className="dashboard-view">
      <div className="section-heading">
        <div>
          <span className="eyebrow">Tenant metrics</span>
          <h1>Dashboard</h1>
        </div>
        <span className="step-indicator">{total} cases</span>
      </div>

      {legacy && (
        <div className="legacy-banner" role="note">
          <strong>Legacy mode</strong> — demo stats from <code>/api/dashboard</code>.{" "}
          <Link href="/login">Sign in</Link> for tenant data.
        </div>
      )}

      {chartData.length === 0 ? (
        <StatePanel kind="empty" />
      ) : (
        <div className="ticket chart-panel">
          <h2 className="chart-title">Cases by {legacy ? "verdict" : "status"}</h2>
          <p className="hint-block">Counts are computed from recent API results in this session.</p>
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="var(--accent)" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
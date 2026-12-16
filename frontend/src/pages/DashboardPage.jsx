import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Banner from "../components/Banner.jsx";
import Badge from "../components/Badge.jsx";
import { formatDate } from "../lib/format.js";

export default function DashboardPage({ onNavigate }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [health, setHealth] = useState(null);
  const [config, setConfig] = useState(null);
  const [stats, setStats] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [latestBenchmark, setLatestBenchmark] = useState(null);
  const [latestPatterns, setLatestPatterns] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, c, s, inc, bench, pat] = await Promise.all([
        api.health(),
        api.config(),
        api.memoryStats(),
        api.incidents(10),
        api.latestBenchmark().catch(() => null),
        api.latestPatterns().catch(() => null),
      ]);
      setHealth(h);
      setConfig(c);
      setStats(s);
      setIncidents(Array.isArray(inc.items) ? inc.items : []);
      setLatestBenchmark(bench);
      setLatestPatterns(pat);
    } catch (err) {
      setError({ message: err.message || "Could not load dashboard data.", details: err.details || [] });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="card-pad space-y-3">
          <div className="h-5 w-1/3 animate-pulse rounded bg-slate-800" />
          <div className="h-24 animate-pulse rounded bg-slate-800/60" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <Banner kind="error" title="Dashboard could not load" details={error.details} action={<button type="button" className="btn-secondary" onClick={load}>Retry</button>}>
        {error.message}
      </Banner>
    );
  }

  const storage = config?.storage_backend || health?.storage?.backend || "—";
  const bank = config?.hindsight_bank_id || "—";
  const model = config?.groq_model || "—";

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card-pad">
          <p className="text-xs text-slate-400">Incidents stored</p>
          <p className="mt-1 text-2xl font-semibold text-slate-50">{incidents.length}</p>
          <p className="mt-1 text-xs text-slate-500">recent 10 shown</p>
        </div>
        <div className="card-pad">
          <p className="text-xs text-slate-400">Verified feedback</p>
          <p className="mt-1 text-2xl font-semibold text-slate-50">{stats?.feedback_total ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">memory syncs: {stats?.retain_success ?? 0}</p>
        </div>
        <div className="card-pad">
          <p className="text-xs text-slate-400">Hindsight</p>
          <p className="mt-1 text-2xl font-semibold text-slate-50">{config?.hindsight_configured ? "On" : "Off"}</p>
          <p className="mt-1 text-xs text-slate-500">bank: {bank}</p>
        </div>
        <div className="card-pad">
          <p className="text-xs text-slate-400">Groq model</p>
          <p className="mt-1 text-lg font-semibold text-slate-50">{model}</p>
          <p className="mt-1 text-xs text-slate-500">storage: {storage}</p>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card-pad space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-100">Recent incidents</h2>
            <button type="button" className="btn-ghost !px-2 !py-1 text-xs" onClick={() => onNavigate && onNavigate("incidents")}>
              View all
            </button>
          </div>
          {incidents.length === 0 ? (
            <p className="text-sm text-slate-400">No incidents yet. Analyze an incident to get started.</p>
          ) : (
            <ul className="divide-y divide-slate-800">
              {incidents.slice(0, 5).map((item) => (
                <li key={item.id} className="py-2">
                  <p className="line-clamp-1 text-sm font-medium text-slate-100">{item.title}</p>
                  <p className="text-xs text-slate-400">
                    {item.service || "unknown"} · {item.environment || "—"} · {formatDate(item.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card-pad space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-100">Latest benchmark</h2>
            <button type="button" className="btn-ghost !px-2 !py-1 text-xs" onClick={() => onNavigate && onNavigate("benchmark")}>
              Open
            </button>
          </div>
          {!latestBenchmark || !latestBenchmark.report ? (
            <p className="text-sm text-slate-400">No benchmark run yet.</p>
          ) : (
            <div className="space-y-2 text-sm">
              <p className="text-slate-300">Run {latestBenchmark.report.id?.slice(0, 8) || "—"}</p>
              <p className="text-slate-400">
                Sample size: {latestBenchmark.report.summary?.sample_size ?? "—"} · Quality delta:{" "}
                {latestBenchmark.report.summary?.delta?.quality_score ?? "—"}
              </p>
              <div className="flex flex-wrap gap-2">
                <Badge tone="emerald">with memory: {latestBenchmark.report.summary?.with_hindsight?.quality_score ?? "—"}</Badge>
                <Badge tone="slate">without: {latestBenchmark.report.summary?.without_hindsight?.quality_score ?? "—"}</Badge>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card-pad space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">Learned patterns</h2>
          <button type="button" className="btn-ghost !px-2 !py-1 text-xs" onClick={() => onNavigate && onNavigate("patterns")}>
            Open
          </button>
        </div>
        {!latestPatterns || !latestPatterns.report ? (
          <p className="text-sm text-slate-400">No Reflect report yet.</p>
        ) : (
          <div className="space-y-2 text-sm">
            <p className="text-slate-300">{latestPatterns.report.summary || "Patterns report available."}</p>
            <p className="text-xs text-slate-500">Sources: {latestPatterns.report.based_on?.length ?? 0}</p>
          </div>
        )}
      </div>
    </div>
  );
}

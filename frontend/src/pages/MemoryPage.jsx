import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Badge from "../components/Badge.jsx";
import Banner from "../components/Banner.jsx";
import { formatDate, shortId } from "../lib/format.js";

const EVENT_TONE = {
  retain_success: "emerald",
  retain_failed: "rose",
  demo_seed: "sky",
  feedback_retry: "amber",
};

function StatCard({ label, value, hint, tone = "slate" }) {
  const valueTone = {
    emerald: "text-emerald-300",
    rose: "text-rose-300",
    amber: "text-amber-300",
    slate: "text-slate-100",
  }[tone];
  return (
    <div className="card p-4">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${valueTone}`}>{value}</p>
      {hint ? <p className="mt-0.5 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

export default function MemoryPage({ onDataChanged }) {
  const [stats, setStats] = useState(null);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statsData, eventsData] = await Promise.all([api.memoryStats(), api.memoryEvents(80)]);
      setStats(statsData);
      setEvents(Array.isArray(eventsData.items) ? eventsData.items : []);
    } catch (err) {
      setError({ message: err.message || "Could not load memory data.", details: err.details || [] });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function seed() {
    setSeeding(true);
    setError(null);
    setNotice(null);
    try {
      const response = await api.seedMemory(24);
      setNotice(
        `Seeded ${response.seeded ?? 24} synthetic history incidents into bank "${response.bank_id}" in ${response.chunks ?? "?"
        } Hindsight batch(es). Token usage: ${response.usage?.total_tokens ?? "n/a"}.`
      );
      await refresh();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError({ message: err.message || "Seeding failed.", details: err.details || [] });
    } finally {
      setSeeding(false);
    }
  }

  return (
    <div className="space-y-5">
      {error ? (
        <Banner kind="error" title="Memory request failed" details={error.details}>
          {error.message}
        </Banner>
      ) : null}
      {notice ? <Banner kind="success">{notice}</Banner> : null}

      <div className="card-pad">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-50">Hindsight memory bank</h2>
            <p className="mt-0.5 max-w-2xl text-sm text-slate-400">
              Human-verified outcomes live in Hindsight Cloud. Recall is used for every analysis, Retain stores verified feedback,
              and Reflect finds recurring patterns across incidents.
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <Badge tone="cyan">demo bank: {stats?.hindsight_bank_id || "—"}</Badge>
              <Badge tone="slate">benchmark bank: {stats?.bench_bank_id || "—"}</Badge>
              <Badge tone="slate">storage: {stats?.storage_backend || "—"}</Badge>
              <Badge tone={stats?.hindsight_configured ? "emerald" : "rose"}>
                {stats?.hindsight_configured ? "Hindsight connected" : "Hindsight not configured"}
              </Badge>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary" onClick={refresh} disabled={loading || seeding}>
              {loading ? "Loading…" : "Refresh"}
            </button>
            <button type="button" className="btn-primary" onClick={seed} disabled={seeding || !stats?.hindsight_configured}>
              {seeding ? "Seeding history…" : "Seed 24 history incidents"}
            </button>
          </div>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Seeding is safe to repeat: records use stable document IDs (<span className="mono">fixmemory-history-hist-01</span> …), so
          re-seeding updates the same memories. Seeding puts the 24 synthetic history incidents into the demo bank. The 12
          evaluation incidents are never seeded.
        </p>
      </div>

      {stats ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <StatCard label="Verified successes" value={stats.verified_success ?? 0} hint="Stored as reusable fixes" tone="emerald" />
          <StatCard label="Verified failures" value={stats.verified_failed ?? 0} hint="Guardrail blocks repeats" tone="rose" />
          <StatCard label="Partial results" value={stats.partial ?? 0} hint="Weak evidence" tone="slate" />
          <StatCard label="Pending sync" value={stats.pending_sync ?? 0} hint="Retry from the incident view" tone={stats.pending_sync > 0 ? "amber" : "slate"} />
          <StatCard label="Memory events" value={stats.memory_events_total ?? 0} hint={`${stats.synced ?? 0} feedback synced`} tone="slate" />
        </div>
      ) : null}

      <div className="card-pad">
        <h3 className="section-title">Memory events</h3>
        <p className="mt-0.5 text-xs text-slate-500">
          Audit trail of every Hindsight Retain attempt and demo seed. Stored in Supabase.
        </p>
        {loading && events.length === 0 ? (
          <div className="mt-3 space-y-2">
            <div className="h-10 animate-pulse rounded bg-slate-800/60" />
            <div className="h-10 animate-pulse rounded bg-slate-800/40" />
          </div>
        ) : events.length === 0 ? (
          <p className="mt-3 rounded-lg border border-dashed border-slate-700 p-4 text-sm text-slate-400">
            No memory events yet. Seed the history incidents, or analyze an incident and submit verified feedback.
          </p>
        ) : (
          <div className="table-wrap mt-3">
            <table className="min-w-full divide-y divide-slate-800">
              <thead className="bg-slate-900">
                <tr>
                  <th className="th">Time</th>
                  <th className="th">Event</th>
                  <th className="th">Status</th>
                  <th className="th">Outcome</th>
                  <th className="th">Document ID</th>
                  <th className="th">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 bg-slate-950/40">
                {events.map((event) => (
                  <tr key={event.id} className="align-top hover:bg-slate-900/50">
                    <td className="td text-xs text-slate-400">{formatDate(event.created_at)}</td>
                    <td className="td">
                      <Badge tone={EVENT_TONE[event.event_type] || "slate"}>{event.event_type}</Badge>
                    </td>
                    <td className="td">
                      <Badge tone={event.status === "synced" ? "emerald" : event.status === "pending" ? "amber" : "slate"}>
                        {event.status || "—"}
                      </Badge>
                    </td>
                    <td className="td text-xs">{event.metadata?.outcome || event.metadata?.verified_outcome || "—"}</td>
                    <td className="td mono text-slate-400" title={event.document_id}>
                      {String(event.document_id || "").replace("fixmemory-", "")}
                    </td>
                    <td className="td max-w-[360px] whitespace-normal">
                      {event.error ? <p className="text-xs text-amber-300">{event.error}</p> : null}
                      <details>
                        <summary className="cursor-pointer select-none text-xs text-cyan-300">
                          {shortId(event.feedback_id) !== "—" ? `feedback ${shortId(event.feedback_id)}` : "View content"}
                        </summary>
                        <pre className="mono mt-1 max-h-48 overflow-auto whitespace-pre-wrap rounded border border-slate-800 bg-slate-950 p-2 text-slate-300">
                          {event.content || "No content stored for this event."}
                        </pre>
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

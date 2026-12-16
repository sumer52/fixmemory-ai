import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Badge from "../components/Badge.jsx";
import Banner from "../components/Banner.jsx";
import ResultView from "../components/ResultView.jsx";
import { formatDate, shortId, truncate } from "../lib/format.js";

const SEVERITY_TONE = { critical: "rose", high: "amber", medium: "sky", low: "slate" };

export default function IncidentsPage({ onDataChanged }) {
  const [items, setItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState(null);
  const [retrying, setRetrying] = useState(null);
  const [notice, setNotice] = useState(null);

  const loadList = useCallback(async (preferId) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.incidents(50);
      const list = Array.isArray(data.items) ? data.items : [];
      setItems(list);
      setSelectedId((current) => {
        const wanted = preferId || current;
        if (wanted && list.some((item) => item.id === wanted)) return wanted;
        return list.length > 0 ? list[0].id : null;
      });
    } catch (err) {
      setError({ message: err.message || "Could not load incidents.", details: err.details || [] });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadList();
  }, [loadList]);

  const loadDetail = useCallback(async (id) => {
    if (!id) {
      setDetail(null);
      return;
    }
    setDetailLoading(true);
    try {
      const data = await api.incident(id);
      setDetail(data);
    } catch (err) {
      setDetail(null);
      setError({ message: err.message || "Could not load the incident.", details: err.details || [] });
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  async function retryFeedback(feedbackId) {
    setRetrying(feedbackId);
    setNotice(null);
    setError(null);
    try {
      const response = await api.retryFeedback(feedbackId);
      setNotice(response.message || "Retry finished.");
      await loadDetail(selectedId);
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError({ message: err.message || "Retry failed.", details: err.details || [] });
    } finally {
      setRetrying(null);
    }
  }

  const incident = detail?.incident;
  const analyses = Array.isArray(detail?.analyses) ? detail.analyses : [];
  const feedbackList = Array.isArray(detail?.feedback) ? detail.feedback : [];
  const latest = analyses.length > 0 ? analyses[0] : null;

  return (
    <div className="space-y-4">
      {notice ? <Banner kind="success">{notice}</Banner> : null}
      {error ? (
        <Banner
          kind="error"
          title="Request failed"
          details={error.details}
          action={
            <button type="button" className="btn-secondary" onClick={() => loadList(selectedId || undefined)}>
              Refresh
            </button>
          }
        >
          {error.message}
        </Banner>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <aside className="card h-fit">
          <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-100">Recent incidents</h2>
            <button type="button" className="btn-ghost !px-2 !py-1 text-xs" onClick={() => loadList(selectedId || undefined)} disabled={loading}>
              Refresh
            </button>
          </div>
          {loading ? (
            <div className="space-y-2 p-4">
              <div className="h-12 animate-pulse rounded bg-slate-800/70" />
              <div className="h-12 animate-pulse rounded bg-slate-800/50" />
              <div className="h-12 animate-pulse rounded bg-slate-800/40" />
            </div>
          ) : items.length === 0 ? (
            <p className="p-4 text-sm text-slate-400">No incidents yet. Analyze an incident on the Analyze tab.</p>
          ) : (
            <ul className="max-h-[560px] divide-y divide-slate-800 overflow-y-auto xl:max-h-[70vh]">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(item.id)}
                    className={`w-full px-4 py-3 text-left transition ${
                      selectedId === item.id ? "bg-cyan-500/10 ring-1 ring-inset ring-cyan-500/30" : "hover:bg-slate-800/50"
                    }`}
                  >
                    <p className="line-clamp-1 text-sm font-medium text-slate-100">{item.title}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
                      <span>{item.service || "unknown"}</span>
                      {item.version ? <span>· v{item.version}</span> : null}
                      <span>· {item.environment || "—"}</span>
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-1.5">
                      <Badge tone={SEVERITY_TONE[item.severity] || "slate"}>{item.severity || "unknown"}</Badge>
                      <span className="text-[11px] text-slate-500">{formatDate(item.created_at)}</span>
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <section className="min-w-0 space-y-4">
          {detailLoading ? (
            <div className="card-pad space-y-3">
              <div className="h-5 w-1/2 animate-pulse rounded bg-slate-800" />
              <div className="h-24 animate-pulse rounded bg-slate-800/60" />
              <div className="h-24 animate-pulse rounded bg-slate-800/40" />
            </div>
          ) : null}

          {!detailLoading && !incident ? (
            <div className="card-pad border-dashed text-sm text-slate-400">
              Select an incident from the list to see its stored analysis, memory sources and feedback.
            </div>
          ) : null}

          {!detailLoading && incident ? (
            <>
              <div className="card-pad space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="text-lg font-semibold text-slate-50">{incident.title}</h2>
                    <p className="mt-1 text-xs text-slate-400">
                      {incident.service || "unknown"} · {incident.language || "—"} {incident.framework || ""}{" "}
                      {incident.dependency ? `/ ${incident.dependency}` : ""} · v{incident.version || "—"} ·{" "}
                      {incident.environment || "—"} · {formatDate(incident.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone={SEVERITY_TONE[incident.severity] || "slate"}>{incident.severity || "unknown"}</Badge>
                    <Badge tone="slate">{incident.status || "open"}</Badge>
                    {incident.redacted_count > 0 ? <Badge tone="amber">{incident.redacted_count} secrets redacted</Badge> : null}
                  </div>
                </div>
                {incident.description ? <p className="text-sm leading-relaxed text-slate-300">{incident.description}</p> : null}
                {incident.error_logs ? (
                  <details className="rounded-lg border border-slate-800 bg-slate-950/60">
                    <summary className="cursor-pointer select-none px-3 py-2 text-xs font-medium text-slate-300">
                      Error logs ({incident.error_logs.length} chars)
                    </summary>
                    <pre className="mono max-h-64 overflow-auto whitespace-pre-wrap border-t border-slate-800 p-3 text-slate-300">
                      {incident.error_logs}
                    </pre>
                  </details>
                ) : null}
                <p className="mono text-slate-600">incident {incident.id}</p>
              </div>

              <div className="card-pad">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="section-title">Human-verified feedback ({feedbackList.length})</h3>
                  <span className="text-xs text-slate-500">Only verified outcomes are stored in Hindsight</span>
                </div>
                {feedbackList.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-400">
                    No feedback yet for this incident. Use the form below the analysis to record the real outcome.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {feedbackList.map((item) => (
                      <li key={item.id} className="rounded-lg border border-slate-800 bg-slate-950/40 p-3 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge
                            tone={item.outcome === "success" ? "emerald" : item.outcome === "failed" ? "rose" : "amber"}
                          >
                            {item.outcome === "success" ? "Verified success" : item.outcome === "failed" ? "Verified failed" : "Partial"}
                          </Badge>
                          {item.hindsight_synced ? (
                            <Badge tone="emerald">Synced to Hindsight</Badge>
                          ) : (
                            <Badge tone="amber">Sync pending</Badge>
                          )}
                          <span className="text-xs text-slate-500">{formatDate(item.created_at)}</span>
                          {item.developer ? <span className="text-xs text-slate-400">by {item.developer}</span> : null}
                          {!item.hindsight_synced ? (
                            <button
                              type="button"
                              className="btn-secondary ml-auto !px-2.5 !py-1 text-xs"
                              disabled={retrying === item.id}
                              onClick={() => retryFeedback(item.id)}
                            >
                              {retrying === item.id ? "Retrying…" : "Retry sync"}
                            </button>
                          ) : null}
                        </div>
                        {item.applied_fix ? <p className="mt-2 text-slate-300">Applied: {item.applied_fix}</p> : null}
                        {item.notes ? <p className="mt-1 text-slate-400">Notes: {item.notes}</p> : null}
                        {item.sync_error ? <p className="mt-1 text-xs text-amber-300">Sync note: {item.sync_error}</p> : null}
                        <p className="mono mt-1 text-slate-600">
                          feedback {shortId(item.id)} · {item.hindsight_document_id || item.document_id || "no document id"}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {latest ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="section-title">Stored analysis ({analyses.length}) — newest first</h3>
                    {analyses.length > 1 ? (
                      <span className="text-xs text-slate-500">
                        Older analyses: {analyses.slice(1).map((item) => formatDate(item.created_at)).join(", ")}
                      </span>
                    ) : null}
                  </div>
                  <ResultView
                    result={latest.result}
                    incidentId={incident.id}
                    showFeedback
                    onFeedbackSaved={async () => {
                      await loadDetail(incident.id);
                      if (onDataChanged) onDataChanged();
                    }}
                  />
                </>
              ) : (
                <div className="card-pad text-sm text-slate-400">This incident has no stored analysis.</div>
              )}
            </>
          ) : null}
        </section>
      </div>
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Badge from "../components/Badge.jsx";
import Banner from "../components/Banner.jsx";
import { formatDate, formatMs } from "../lib/format.js";

export default function PatternsPage() {
  const [report, setReport] = useState(null);
  const [focus, setFocus] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const loadLatest = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.latestPatterns();
      setReport(data.report || null);
    } catch (err) {
      setError({ message: err.message || "Could not load the latest pattern report.", details: err.details || [] });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLatest();
  }, [loadLatest]);

  async function run(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await api.reflect(focus.trim());
      setReport(response);
    } catch (err) {
      setError({ message: err.message || "Hindsight Reflect failed.", details: err.details || [] });
    } finally {
      setBusy(false);
    }
  }

  const patterns = Array.isArray(report?.recurring_patterns) ? report.recurring_patterns : [];
  const lessons = Array.isArray(report?.lessons) ? report.lessons : [];
  const risky = Array.isArray(report?.risky_fixes) ? report.risky_fixes : [];
  const sources = Array.isArray(report?.sources) ? report.sources : [];
  const warnings = Array.isArray(report?.warnings) ? report.warnings : [];

  return (
    <div className="space-y-5">
      <form onSubmit={run} className="card-pad space-y-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-50">Recurring patterns with Hindsight Reflect</h2>
          <p className="mt-0.5 text-sm text-slate-400">
            Reflect reads the learned memories and finds repeated root causes, risky fixes and preventive actions across services
            and versions.
          </p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            className="input sm:flex-1"
            value={focus}
            maxLength={500}
            onChange={(event) => setFocus(event.target.value)}
            placeholder="Optional focus, for example: database connection pool incidents"
            aria-label="Reflect focus"
          />
          <button type="submit" className="btn-primary sm:w-auto" disabled={busy}>
            {busy ? "Reflecting…" : "Run Hindsight Reflect"}
          </button>
        </div>
        {busy ? <p className="text-xs text-slate-400">Reflect can take 15–40 seconds. It does not call the language model.</p> : null}
      </form>

      {error ? (
        <Banner
          kind="error"
          title="Reflect request failed"
          details={error.details}
          action={
            <button type="button" className="btn-secondary" onClick={loadLatest} disabled={loading}>
              Reload latest
            </button>
          }
        >
          {error.message}
        </Banner>
      ) : null}

      {loading && !report ? (
        <div className="card-pad space-y-3">
          <div className="h-4 w-1/3 animate-pulse rounded bg-slate-800" />
          <div className="h-20 animate-pulse rounded bg-slate-800/60" />
        </div>
      ) : null}

      {!loading && !report && !error ? (
        <div className="card-pad border-dashed text-sm text-slate-400">
          No pattern report yet. Seed the history incidents or store verified feedback, then run Hindsight Reflect.
        </div>
      ) : null}

      {report ? (
        <>
          <div className="card-pad space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={report.structured_output_available ? "emerald" : "amber"}>
                {report.structured_output_available ? "Structured Hindsight output" : "Raw Hindsight output"}
              </Badge>
              <Badge tone="slate">{patterns.length} patterns</Badge>
              <Badge tone="slate">{lessons.length} lessons</Badge>
              <Badge tone="sky">{sources.length} source memories</Badge>
              <span className="ml-auto text-xs text-slate-500">
                {formatDate(report.created_at)} · {formatMs(report.latency_ms)}
              </span>
            </div>
            <p className="text-sm leading-relaxed text-slate-200">{report.summary || "Hindsight returned no summary."}</p>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
              <span>
                bank <span className="mono text-slate-300">{report.bank_id}</span>
              </span>
              {report.focus ? (
                <span>
                  focus <span className="text-slate-300">{report.focus}</span>
                </span>
              ) : null}
              {report.usage?.total_tokens ? (
                <span>
                  tokens <span className="text-slate-300">{report.usage.total_tokens}</span>
                </span>
              ) : null}
            </div>
            {warnings.length > 0 ? <Banner kind="warning" title="Reflect notes" details={warnings} /> : null}
          </div>

          {patterns.length > 0 ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {patterns.map((pattern, index) => (
                <article key={index} className="card-pad space-y-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h3 className="text-base font-semibold text-slate-50">{pattern.title}</h3>
                    {pattern.frequency ? <Badge tone="cyan">{pattern.frequency}</Badge> : null}
                  </div>
                  {pattern.description ? <p className="text-sm leading-relaxed text-slate-300">{pattern.description}</p> : null}
                  {Array.isArray(pattern.affected_services) && pattern.affected_services.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {pattern.affected_services.map((service) => (
                        <Badge key={service} tone="slate">
                          {service}
                        </Badge>
                      ))}
                      {(pattern.environments || []).map((env) => (
                        <Badge key={`env-${env}`} tone="indigo">
                          {env}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  {pattern.recommended_action ? (
                    <p className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-2.5 text-sm text-emerald-100">
                      <span className="font-semibold">Preventive action:</span> {pattern.recommended_action}
                    </p>
                  ) : null}
                </article>
              ))}
            </div>
          ) : null}

          <div className="grid gap-4 lg:grid-cols-2">
            {lessons.length > 0 ? (
              <section className="card-pad">
                <h3 className="section-title">Lessons</h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-200">
                  {lessons.map((lesson, index) => (
                    <li key={index}>{lesson}</li>
                  ))}
                </ul>
              </section>
            ) : null}
            {risky.length > 0 ? (
              <section className="card-pad border-amber-500/30">
                <h3 className="section-title text-amber-300">Risky fixes to watch</h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-amber-100">
                  {risky.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              </section>
            ) : null}
          </div>

          {!report.structured_output_available && report.text ? (
            <section className="card-pad">
              <h3 className="section-title">Raw reflection text</h3>
              <pre className="mono mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-950 p-3 text-slate-300">
                {report.text}
              </pre>
            </section>
          ) : null}

          {sources.length > 0 ? (
            <section className="card-pad">
              <h3 className="section-title">Memories Reflect used ({sources.length})</h3>
              <ul className="mt-2 space-y-1.5">
                {sources.slice(0, 25).map((source, index) => (
                  <li key={source.id || index} className="flex gap-2 rounded border border-slate-800 bg-slate-950/40 px-2.5 py-1.5 text-xs text-slate-300">
                    <span className="mono shrink-0 text-slate-600">{index + 1}</span>
                    <span className="min-w-0 flex-1">{source.text || source.content || JSON.stringify(source)}</span>
                  </li>
                ))}
              </ul>
              {sources.length > 25 ? <p className="mt-2 text-xs text-slate-500">Showing the first 25 of {sources.length} sources.</p> : null}
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

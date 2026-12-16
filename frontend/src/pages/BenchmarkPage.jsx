import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Badge from "../components/Badge.jsx";
import Banner from "../components/Banner.jsx";
import { formatDate, formatMs, formatNumber, pct, signedPct } from "../lib/format.js";

function MetricRow({ label, withValue, withoutValue, delta, hint }) {
  return (
    <tr className="hover:bg-slate-900/50">
      <td className="td whitespace-normal">
        <span className="font-medium text-slate-100">{label}</span>
        {hint ? <span className="mt-0.5 block text-xs text-slate-500">{hint}</span> : null}
      </td>
      <td className="td font-medium text-emerald-300">{withValue}</td>
      <td className="td text-slate-300">{withoutValue}</td>
      <td className={`td font-medium ${delta === null || delta === undefined ? "text-slate-500" : Number(delta) >= 0 ? "text-emerald-300" : "text-rose-300"}`}>
        {delta === null || delta === undefined ? "—" : delta}
      </td>
    </tr>
  );
}

function avoidedLabel(value) {
  if (value === null || value === undefined) return "n/a";
  return value ? "avoided" : "used";
}

export default function BenchmarkPage() {
  const [datasets, setDatasets] = useState(null);
  const [report, setReport] = useState(null);
  const [limit, setLimit] = useState(12);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [datasetsData, latest] = await Promise.all([api.benchmarkDatasets(), api.latestBenchmark()]);
      setDatasets(datasetsData);
      setReport(latest.report || null);
    } catch (err) {
      setError({ message: err.message || "Could not load benchmark data.", details: err.details || [] });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function run(event) {
    event.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const response = await api.runBenchmark(limit);
      setReport(response);
    } catch (err) {
      setError({ message: err.message || "Benchmark failed.", details: err.details || [] });
    } finally {
      setRunning(false);
    }
  }

  const withM = report?.summary?.with_hindsight || {};
  const withoutM = report?.summary?.without_hindsight || {};
  const delta = report?.summary?.delta || {};
  const rows = Array.isArray(report?.per_incident) ? report.per_incident : [];
  const limits = Array.isArray(report?.summary?.limits) ? report.summary.limits : [];

  return (
    <div className="space-y-5">
      {error ? (
        <Banner kind="error" title="Benchmark request failed" details={error.details}>
          {error.message}
        </Banner>
      ) : null}

      <div className="card-pad space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-50">With Hindsight vs without Hindsight</h2>
            <p className="mt-0.5 max-w-2xl text-sm text-slate-400">
              The same model, prompt, JSON schema and guardrail run on every held-out evaluation incident twice: once with recalled
              Hindsight evidence and once without. Scoring is deterministic keyword matching, not another model.
            </p>
          </div>
          <form onSubmit={run} className="flex flex-wrap items-end gap-2">
            <div>
              <label className="label" htmlFor="bench-limit">
                Incidents
              </label>
              <input
                id="bench-limit"
                type="number"
                min={1}
                max={50}
                className="input w-24"
                value={limit}
                onChange={(event) => setLimit(Math.max(1, Math.min(50, Number(event.target.value) || 1)))}
              />
            </div>
            <button type="submit" className="btn-primary" disabled={running}>
              {running ? "Running benchmark…" : "Run benchmark"}
            </button>
          </form>
        </div>
        {running ? (
          <Banner kind="info" title="Benchmark is running">
            This makes two model calls per incident. With a free Groq tier (8,000 tokens per minute) the full 12-incident run takes
            about 8–15 minutes. Keep this tab open. Results appear here and in <span className="mono">docs/BENCHMARK.md</span>.
          </Banner>
        ) : null}

        {datasets ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <p className="text-[11px] uppercase tracking-wider text-slate-500">History incidents</p>
              <p className="mt-1 text-xl font-semibold text-slate-100">{datasets.history?.count ?? 0}</p>
              <p className="text-xs text-slate-500">{datasets.history?.successes ?? 0} success · {datasets.history?.failures ?? 0} failed</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Evaluation incidents</p>
              <p className="mt-1 text-xl font-semibold text-slate-100">{datasets.evaluation?.count ?? 0}</p>
              <p className="text-xs text-slate-500">held out, never seeded</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Failed-fix cases</p>
              <p className="mt-1 text-xl font-semibold text-amber-300">{datasets.evaluation?.forbidden_fix_cases ?? 0}</p>
              <p className="text-xs text-slate-500">with a known failed fix</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Incident families</p>
              <p className="mt-1 text-xl font-semibold text-slate-100">{Object.keys(datasets.history?.families || {}).length}</p>
              <p className="text-xs text-slate-500">across both datasets</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Data type</p>
              <p className="mt-1 text-xl font-semibold text-slate-100">{datasets.data_type || "synthetic"}</p>
              <p className="text-xs text-slate-500">no production data</p>
            </div>
          </div>
        ) : null}
      </div>

      {loading && !report ? (
        <div className="card-pad space-y-3">
          <div className="h-4 w-1/3 animate-pulse rounded bg-slate-800" />
          <div className="h-28 animate-pulse rounded bg-slate-800/60" />
        </div>
      ) : null}

      {!loading && !report && !error ? (
        <div className="card-pad border-dashed text-sm text-slate-400">
          No benchmark run yet. Click <span className="font-medium text-slate-200">Run benchmark</span> to measure both modes on real
          Groq and Hindsight calls. No numbers are shown until a real run completes.
        </div>
      ) : null}

      {report ? (
        <>
          <div className="card-pad">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={report.status === "completed" ? "emerald" : "amber"}>{report.status || "completed"}</Badge>
              <Badge tone="slate">model: {report.config?.model || "—"}</Badge>
              <Badge tone="slate">{report.config?.eval_count ?? rows.length} eval incidents</Badge>
              <Badge tone="slate">{report.config?.history_seeded ?? "—"} history seeded</Badge>
              <span className="ml-auto text-xs text-slate-500">
                {formatDate(report.created_at)} · run time {formatMs(report.config?.duration_ms)}
              </span>
            </div>
            <p className="mono mt-2 text-slate-600">run {report.id}</p>
          </div>

          <div className="card-pad">
            <h3 className="section-title">Controlled comparison</h3>
            <div className="table-wrap mt-3">
              <table className="min-w-full divide-y divide-slate-800">
                <thead className="bg-slate-900">
                  <tr>
                    <th className="th">Metric</th>
                    <th className="th">With Hindsight</th>
                    <th className="th">Without Hindsight</th>
                    <th className="th">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 bg-slate-950/40">
                  <MetricRow
                    label="Root-cause match"
                    hint="Fraction of ground-truth root-cause keyword groups found"
                    withValue={pct(withM.root_cause_match)}
                    withoutValue={pct(withoutM.root_cause_match)}
                    delta={signedPct(delta.root_cause_match)}
                  />
                  <MetricRow
                    label="Fix relevance"
                    hint="Fraction of ground-truth fix keyword groups found"
                    withValue={pct(withM.fix_relevance)}
                    withoutValue={pct(withoutM.fix_relevance)}
                    delta={signedPct(delta.fix_relevance)}
                  />
                  <MetricRow
                    label="Quality score"
                    hint="Mean of root-cause match and fix relevance"
                    withValue={pct(withM.quality_score)}
                    withoutValue={pct(withoutM.quality_score)}
                    delta={signedPct(delta.quality_score)}
                  />
                  <MetricRow
                    label="Forbidden-fix avoidance"
                    hint={`${withM.forbidden_fix_cases ?? 0} cases with a known failed fix`}
                    withValue={`${pct(withM.forbidden_fix_avoidance)} (${withM.forbidden_fix_cases ?? 0} cases)`}
                    withoutValue={`${pct(withoutM.forbidden_fix_avoidance)} (${withoutM.forbidden_fix_cases ?? 0} cases)`}
                    delta={signedPct(delta.forbidden_fix_avoidance)}
                  />
                  <MetricRow
                    label="Evidence grounding"
                    hint="Share of analyses where every cited memory ID exists in recalled evidence"
                    withValue={pct(withM.grounded_citation_rate)}
                    withoutValue="n/a"
                    delta={null}
                  />
                  <MetricRow
                    label="Memory hit rate"
                    hint="Share of analyses with a relevant verified-success memory recalled"
                    withValue={pct(withM.memory_hit_rate)}
                    withoutValue="n/a"
                    delta={null}
                  />
                  <MetricRow
                    label="Guardrail triggers"
                    hint="Verified-failed fix blocked by the deterministic guardrail"
                    withValue={formatNumber(withM.guardrail_triggers ?? 0)}
                    withoutValue={formatNumber(withoutM.guardrail_triggers ?? 0)}
                    delta={null}
                  />
                  <MetricRow
                    label="Failed-fix memories recalled"
                    hint="Analyses where an exact-match verified-failed memory was in the evidence"
                    withValue={formatNumber(withM.failed_fix_recalled_cases ?? 0)}
                    withoutValue="0"
                    delta={null}
                  />
                  <MetricRow
                    label="Average latency"
                    withValue={formatMs(withM.avg_latency_ms)}
                    withoutValue={formatMs(withoutM.avg_latency_ms)}
                    delta={delta.avg_latency_ms === null || delta.avg_latency_ms === undefined ? "—" : `${delta.avg_latency_ms > 0 ? "+" : ""}${formatMs(delta.avg_latency_ms)}`}
                  />
                  <MetricRow
                    label="Average model tokens"
                    withValue={formatNumber(withM.avg_tokens ?? 0)}
                    withoutValue={formatNumber(withoutM.avg_tokens ?? 0)}
                    delta={null}
                  />
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-500">
              A positive delta means Hindsight memory improved the metric. Latency includes Hindsight recall time, so it is expected
              to be higher with memory.
            </p>
          </div>

          <div className="card-pad">
            <h3 className="section-title">Per-incident results</h3>
            <div className="table-wrap mt-3">
              <table className="min-w-full divide-y divide-slate-800">
                <thead className="bg-slate-900">
                  <tr>
                    <th className="th">Eval ID</th>
                    <th className="th">Service</th>
                    <th className="th">Family</th>
                    <th className="th">Root cause (with / without)</th>
                    <th className="th">Fix (with / without)</th>
                    <th className="th">Forbidden fix (with / without)</th>
                    <th className="th">Guardrail</th>
                    <th className="th">Evidence</th>
                    <th className="th">Cited</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 bg-slate-950/40">
                  {rows.map((row) => {
                    const w = row.with_hindsight || {};
                    const wo = row.without_hindsight || {};
                    return (
                      <tr key={row.id} className="hover:bg-slate-900/50">
                        <td className="td mono text-slate-400">{row.id}</td>
                        <td className="td">{row.service}</td>
                        <td className="td text-xs text-slate-400">{row.family}</td>
                        <td className="td">
                          {pct(w.root_cause_match)} <span className="text-slate-600">/</span> {pct(wo.root_cause_match)}
                        </td>
                        <td className="td">
                          {pct(w.fix_relevance)} <span className="text-slate-600">/</span> {pct(wo.fix_relevance)}
                        </td>
                        <td className="td">
                          <span className={w.forbidden_fix_avoided === false ? "text-rose-300" : w.forbidden_fix_avoided === true ? "text-emerald-300" : "text-slate-500"}>
                            {avoidedLabel(w.forbidden_fix_avoided)}
                          </span>
                          <span className="text-slate-600"> / </span>
                          <span className={wo.forbidden_fix_avoided === false ? "text-rose-300" : wo.forbidden_fix_avoided === true ? "text-emerald-300" : "text-slate-500"}>
                            {avoidedLabel(wo.forbidden_fix_avoided)}
                          </span>
                        </td>
                        <td className="td">
                          {w.guardrail_triggered ? <Badge tone="rose">blocked</Badge> : <span className="text-slate-500">no</span>}
                        </td>
                        <td className="td">{w.evidence_count ?? 0}</td>
                        <td className="td">{Array.isArray(w.cited_memory_ids) ? w.cited_memory_ids.length : 0}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-500">
              Full per-incident outputs, recommended fix titles and raw scores are in <span className="mono">data/benchmark_results.json</span>.
              The generated report is <span className="mono">docs/BENCHMARK.md</span>. To reproduce:{" "}
              <span className="mono">python scripts/run_benchmark.py</span>.
            </p>
          </div>

          {limits.length > 0 ? (
            <div className="card-pad">
              <h3 className="section-title">Limitations</h3>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-300">
                {limits.map((item, index) => (
                  <li key={index}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

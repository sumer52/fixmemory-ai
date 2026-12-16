import Badge from "./Badge.jsx";
import Banner from "./Banner.jsx";
import EvidenceCard from "./EvidenceCard.jsx";
import FeedbackForm from "./FeedbackForm.jsx";
import { MODE_META, formatDate, formatMs, formatNumber, shortId } from "../lib/format.js";

function ListBlock({ title, items, ordered = false }) {
  if (!items || items.length === 0) return null;
  const Tag = ordered ? "ol" : "ul";
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</p>
      <Tag className={`mt-1 space-y-1 pl-5 text-sm leading-relaxed text-slate-200 ${ordered ? "list-decimal" : "list-disc"}`}>
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </Tag>
    </div>
  );
}

function FixCard({ fix, tone = "cyan" }) {
  if (!fix) return null;
  const steps = Array.isArray(fix.steps) ? fix.steps.filter(Boolean) : [];
  const commands = Array.isArray(fix.commands) ? fix.commands.filter(Boolean) : [];
  const verification = Array.isArray(fix.verification) ? fix.verification.filter(Boolean) : [];
  return (
    <div className="space-y-3">
      <div>
        <h4 className="text-base font-semibold text-slate-50">{fix.title || "Untitled fix"}</h4>
        {fix.summary ? <p className="mt-1 text-sm leading-relaxed text-slate-300">{fix.summary}</p> : null}
      </div>
      <ListBlock title="Steps" items={steps} ordered />
      {commands.length > 0 ? (
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Commands</p>
          <div className="mt-1 space-y-1.5">
            {commands.map((command, index) => (
              <pre key={index} className="mono overflow-x-auto rounded-md border border-slate-800 bg-slate-950 p-2.5 text-cyan-200">
                {command}
              </pre>
            ))}
          </div>
        </div>
      ) : null}
      <ListBlock title="How to verify" items={verification} />
      {!steps.length && !commands.length && !verification.length && !fix.summary ? (
        <p className="text-sm text-slate-500">No details were returned for this fix.</p>
      ) : null}
      <span className={`sr-only ${tone}`}>{tone}</span>
    </div>
  );
}

export default function ResultView({ result, incidentId, showFeedback = true, onFeedbackSaved, compact = false }) {
  if (!result) return null;
  const mode = MODE_META[result.mode] || { label: result.mode || "Unknown mode", tone: "slate" };
  const evidence = Array.isArray(result.evidence) ? result.evidence : [];
  const citedIds = Array.isArray(result.cited_memory_ids) ? result.cited_memory_ids : [];
  const citedSet = new Set(citedIds);
  const root = result.root_cause || {};
  const confidence = Number.isFinite(Number(root.confidence)) ? Math.max(0, Math.min(1, Number(root.confidence))) : null;
  const guardrail = result.guardrail || {};
  const avoided = Array.isArray(result.avoided_solutions) ? result.avoided_solutions : [];
  const alternatives = Array.isArray(result.alternative_fixes) ? result.alternative_fixes : [];
  const versionNotes = Array.isArray(result.version_notes) ? result.version_notes : [];
  const warnings = Array.isArray(result.warnings) ? result.warnings : [];
  const recommendedFix = result.recommended_fix || null;
  const defaultFix = recommendedFix ? `${recommendedFix.title || ""}: ${recommendedFix.summary || ""}`.replace(/: $/, "") : "";

  return (
    <div className="space-y-4">
      <div className="card-pad space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={mode.tone}>{mode.label}</Badge>
          {result.memory_used ? <Badge tone="emerald">Memory evidence used</Badge> : <Badge tone="slate">No memory evidence used</Badge>}
          {guardrail.triggered ? <Badge tone="rose">Guardrail blocked a repeated failed fix</Badge> : null}
          {guardrail.withheld ? <Badge tone="amber">Recommendation withheld</Badge> : null}
          {evidence.length > 0 ? <Badge tone="sky">{evidence.length} memories recalled</Badge> : null}
          <span className="ml-auto text-xs text-slate-500">{formatDate(result.created_at)}</span>
        </div>

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
          {result.llm?.model ? (
            <span>
              model <span className="text-slate-200">{result.llm.model}</span>
            </span>
          ) : null}
          <span>
            total <span className="text-slate-200">{formatMs(result.timings?.total_ms)}</span>
          </span>
          {result.timings?.recall_ms !== undefined ? (
            <span>
              recall <span className="text-slate-200">{formatMs(result.timings.recall_ms)}</span>
            </span>
          ) : null}
          {result.timings?.llm_ms !== undefined ? (
            <span>
              model <span className="text-slate-200">{formatMs(result.timings.llm_ms)}</span>
            </span>
          ) : null}
          {result.llm?.usage?.total_tokens ? (
            <span>
              tokens <span className="text-slate-200">{formatNumber(result.llm.usage.total_tokens)}</span>
            </span>
          ) : null}
          {result.redacted_count > 0 ? <span className="text-amber-300">{result.redacted_count} secret patterns redacted</span> : null}
          {result.analysis_id ? (
            <span className="mono text-slate-600" title={result.analysis_id}>
              analysis {shortId(result.analysis_id)}
            </span>
          ) : null}
        </div>

        {warnings.length > 0 ? (
          <Banner kind="warning" title="Notes about this analysis" details={warnings} />
        ) : null}
      </div>

      {guardrail.triggered || guardrail.withheld ? (
        <Banner kind="error" title="Guardrail: a previously failed fix was blocked">
          {guardrail.notes || "The model proposed a fix that failed before in this environment and major version. It was removed."}
          {Array.isArray(guardrail.blocked) && guardrail.blocked.length > 0 ? (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
              {guardrail.blocked.map((item, index) => (
                <li key={index}>
                  {item.candidate ? <span className="font-medium">{item.candidate}</span> : null}
                  {item.memory_id ? <span className="mono"> (memory {shortId(item.memory_id)})</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
        </Banner>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card-pad">
          <div className="flex items-start justify-between gap-2">
            <h3 className="section-title">Root cause</h3>
            {root.category ? <Badge tone="indigo">{root.category}</Badge> : null}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-100">{root.summary || "No root cause was returned."}</p>
          {root.reasoning ? <p className="mt-2 text-sm leading-relaxed text-slate-400">{root.reasoning}</p> : null}
          {confidence !== null ? (
            <div className="mt-3">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Model confidence</span>
                <span className="text-slate-200">{Math.round(confidence * 100)}%</span>
              </div>
              <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-800">
                <div
                  className={`h-full rounded-full ${confidence >= 0.75 ? "bg-emerald-400" : confidence >= 0.5 ? "bg-cyan-400" : "bg-amber-400"}`}
                  style={{ width: `${Math.round(confidence * 100)}%` }}
                />
              </div>
            </div>
          ) : null}
        </section>

        <section className="card-pad">
          <div className="flex items-center justify-between gap-2">
            <h3 className="section-title">Recommended fix</h3>
            {recommendedFix ? <Badge tone="cyan">Actionable</Badge> : null}
          </div>
          <div className="mt-2">
            <FixCard fix={recommendedFix} />
          </div>
        </section>
      </div>

      {(alternatives.length > 0 || avoided.length > 0 || versionNotes.length > 0) && (
        <div className="grid gap-4 lg:grid-cols-2">
          {alternatives.length > 0 ? (
            <section className="card-pad space-y-3">
              <h3 className="section-title">Alternative fixes</h3>
              {alternatives.map((fix, index) => (
                <div key={index} className="rounded-lg border border-slate-800 bg-slate-950/40 p-3">
                  <FixCard fix={fix} tone="slate" />
                </div>
              ))}
            </section>
          ) : null}

          <div className="space-y-4">
            {avoided.length > 0 ? (
              <section className="card-pad border-amber-500/30">
                <h3 className="section-title text-amber-300">Solutions to avoid</h3>
                <ul className="mt-2 space-y-2">
                  {avoided.map((item, index) => (
                    <li key={index} className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-2.5 text-sm">
                      <p className="font-medium text-amber-100">{item.solution || "Previously failed fix"}</p>
                      {item.reason ? <p className="mt-1 text-xs leading-relaxed text-amber-200/80">{item.reason}</p> : null}
                      {item.memory_id ? <p className="mono mt-1 text-amber-300/60">memory {shortId(item.memory_id)}</p> : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            {versionNotes.length > 0 ? (
              <section className="card-pad">
                <h3 className="section-title">Version and environment notes</h3>
                <ListBlock title="" items={versionNotes} />
              </section>
            ) : null}
          </div>
        </div>
      )}

      <section className="card-pad">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="section-title">Memory sources from Hindsight</h3>
          {citedIds.length > 0 ? (
            <span className="text-xs text-slate-400">
              {citedIds.length} of {evidence.length} recalled memories cited in the answer
            </span>
          ) : (
            <span className="text-xs text-slate-500">No memory IDs cited</span>
          )}
        </div>
        {evidence.length === 0 ? (
          <p className="mt-2 rounded-lg border border-dashed border-slate-700 bg-slate-950/40 p-4 text-sm text-slate-400">
            {result.mode === "without_hindsight"
              ? "This analysis ran without Hindsight memory. It used the model's own knowledge only."
              : result.mode === "hindsight_unavailable"
              ? "Hindsight was not available, so no memories were used. The answer is based on the incident only."
              : "Hindsight recall returned no relevant memory for this incident. The answer is based on the incident only."}
          </p>
        ) : (
          <div className="mt-3 grid gap-3 xl:grid-cols-2">
            {evidence.map((item, index) => (
              <EvidenceCard key={item.id || index} item={item} index={index} cited={citedSet.has(item.id)} />
            ))}
          </div>
        )}
        {evidence.length > 0 ? (
          <p className="mt-3 text-xs text-slate-500">
            Recalled from the Hindsight bank <span className="mono text-slate-400">fixmemory-ai</span>. Each card shows the
            recorded outcome and how well its environment and major version match this incident.
          </p>
        ) : null}
      </section>

      {showFeedback && incidentId ? (
        <FeedbackForm incidentId={incidentId} defaultFix={defaultFix} onSaved={onFeedbackSaved} />
      ) : null}
    </div>
  );
}

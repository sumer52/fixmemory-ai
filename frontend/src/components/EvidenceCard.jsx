import Badge from "./Badge.jsx";
import { COMPAT_META, OUTCOME_META, TONE_CLASSES, shortId } from "../lib/format.js";

export default function EvidenceCard({ item, cited = false, index }) {
  const outcome = OUTCOME_META[item.outcome] || OUTCOME_META.unverified;
  const compat = COMPAT_META[item.compatibility] || COMPAT_META.unknown;
  const score = item.score === null || item.score === undefined ? null : Number(item.score);

  return (
    <article
      className={`rounded-lg border p-3 transition ${
        cited ? "border-cyan-500/40 bg-cyan-500/[0.04]" : "border-slate-800 bg-slate-950/40"
      }`}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mono text-slate-500">#{index + 1}</span>
        <Badge tone={outcome.tone}>{outcome.label}</Badge>
        <Badge tone={compat.tone}>{compat.label}</Badge>
        {cited ? <Badge tone="cyan">Cited in answer</Badge> : null}
        {score !== null ? (
          <span className="ml-auto text-[11px] text-slate-500" title="Hindsight relevance score">
            score {score.toFixed(3)}
          </span>
        ) : null}
      </div>

      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-400">
        <span>
          service <span className="text-slate-200">{item.service || "unknown"}</span>
        </span>
        <span>
          version <span className="text-slate-200">{item.memory_version || "unknown"}</span>
        </span>
        <span>
          env <span className="text-slate-200">{item.memory_environment || "unknown"}</span>
        </span>
        {item.root_cause ? (
          <span>
            category <span className="text-slate-200">{item.root_cause.length > 60 ? `${item.root_cause.slice(0, 60)}…` : item.root_cause}</span>
          </span>
        ) : null}
        <span className="mono text-slate-600" title={`Memory ID: ${item.id}`}>
          mem {shortId(item.id)}
        </span>
      </div>

      <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-200">{item.text}</p>

      {item.solution_title || item.solution_summary ? (
        <div className="mt-2 rounded-md border border-slate-800 bg-slate-900/60 p-2.5">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Recorded fix</p>
          {item.solution_title ? <p className="mt-0.5 text-sm font-medium text-slate-100">{item.solution_title}</p> : null}
          {item.solution_summary ? <p className="mt-1 text-xs leading-relaxed text-slate-300">{item.solution_summary}</p> : null}
          {item.solution_steps ? (
            <p className="mt-1 text-xs leading-relaxed text-slate-400">Steps: {item.solution_steps}</p>
          ) : null}
        </div>
      ) : null}

      {item.outcome === "verified_failed" && item.failure_notes ? (
        <p className={`mt-2 rounded-md border px-2.5 py-2 text-xs leading-relaxed ${TONE_CLASSES.rose}`}>
          <span className="font-semibold">Why it failed:</span> {item.failure_notes}
        </p>
      ) : null}

      <p className="mt-2 text-xs italic text-slate-400">{item.relevance_reason}</p>
    </article>
  );
}

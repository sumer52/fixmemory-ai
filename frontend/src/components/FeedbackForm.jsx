import { useState } from "react";
import { api } from "../lib/api.js";
import Banner from "./Banner.jsx";

const OUTCOMES = [
  { value: "success", label: "Worked — fix resolved the incident" },
  { value: "failed", label: "Failed — fix did not resolve the incident" },
  { value: "partial", label: "Partial — mixed or temporary result" },
];

export default function FeedbackForm({ incidentId, defaultFix = "", onSaved }) {
  const [outcome, setOutcome] = useState("success");
  const [appliedFix, setAppliedFix] = useState(defaultFix);
  const [notes, setNotes] = useState("");
  const [developer, setDeveloper] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(null);

  const needsNotes = outcome === "failed" && notes.trim().length < 5;
  const canSubmit = Boolean(incidentId) && verified && !needsNotes && !busy;

  async function submit(event) {
    event.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const response = await api.feedback(incidentId, {
        outcome,
        verified: true,
        applied_fix: appliedFix,
        notes,
        developer,
      });
      setSaved(response);
      if (response?.feedback?.hindsight_synced) {
        setNotes("");
        setAppliedFix("");
        setVerified(false);
      }
      if (onSaved) onSaved(response);
    } catch (err) {
      setError({ message: err.message || "Could not save feedback.", details: err.details || [] });
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    const feedbackId = saved?.feedback?.id;
    if (!feedbackId) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api.retryFeedback(feedbackId);
      setSaved({ ...response, message: response.message || "Retry finished." });
      if (onSaved) onSaved(response);
    } catch (err) {
      setError({ message: err.message || "Retry failed.", details: err.details || [] });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="card-pad space-y-3">
      <div>
        <h3 className="text-base font-semibold text-slate-100">Human-verified feedback</h3>
        <p className="mt-0.5 text-xs text-slate-400">
          Only a developer-confirmed outcome is kept in Hindsight memory. A failed fix is stored too, so the agent never
          repeats it.
        </p>
      </div>

      {error ? (
        <Banner kind="error" title="Feedback was not saved" details={error.details}>
          {error.message}
        </Banner>
      ) : null}

      {saved?.feedback ? (
        saved.feedback.hindsight_synced ? (
          <Banner kind="success" title="Saved to Hindsight memory">
            Feedback <span className="mono">{saved.feedback.id}</span> is stored with outcome{" "}
            <strong>{saved.feedback.outcome}</strong> and will be recalled for similar incidents.
          </Banner>
        ) : (
          <Banner
            kind="warning"
            title="Saved locally — Hindsight sync is pending"
            action={
              <button type="button" className="btn-secondary" onClick={retry} disabled={busy}>
                {busy ? "Retrying…" : "Retry sync"}
              </button>
            }
          >
            {saved.feedback.sync_error || saved.message || "Hindsight is not reachable right now."} The record is safe and
            can be retried.
          </Banner>
        )
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="fb-outcome">
            Verified outcome
          </label>
          <select id="fb-outcome" className="input" value={outcome} onChange={(event) => setOutcome(event.target.value)}>
            {OUTCOMES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="fb-developer">
            Developer (optional)
          </label>
          <input
            id="fb-developer"
            className="input"
            value={developer}
            maxLength={100}
            onChange={(event) => setDeveloper(event.target.value)}
            placeholder="Your name or handle"
          />
        </div>
      </div>

      <div>
        <label className="label" htmlFor="fb-applied">
          Fix that was actually applied (optional if it matches the recommendation)
        </label>
        <textarea
          id="fb-applied"
          className="input min-h-[70px] resize-y"
          value={appliedFix}
          maxLength={4000}
          onChange={(event) => setAppliedFix(event.target.value)}
          placeholder="What did you change, and which commands or config did you use?"
        />
      </div>

      <div>
        <label className="label" htmlFor="fb-notes">
          Notes {outcome === "failed" ? "(required: explain why it failed)" : "(optional)"}
        </label>
        <textarea
          id="fb-notes"
          className="input min-h-[60px] resize-y"
          value={notes}
          maxLength={2000}
          onChange={(event) => setNotes(event.target.value)}
          placeholder={
            outcome === "failed"
              ? "What went wrong? Which environment and version showed the problem?"
              : "Anything the next engineer should know."
          }
        />
        {needsNotes ? <p className="mt-1 text-xs text-amber-300">Add at least 5 characters to explain the failure.</p> : null}
      </div>

      <label className="flex items-start gap-2 rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-sm text-slate-200">
        <input
          type="checkbox"
          className="mt-0.5 h-4 w-4 accent-cyan-500"
          checked={verified}
          onChange={(event) => setVerified(event.target.checked)}
        />
        <span>I checked this outcome myself. This fix {outcome === "failed" ? "did not work" : outcome === "partial" ? "partly worked" : "worked"} in this environment and version.</span>
      </label>

      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" className="btn-primary" disabled={!canSubmit}>
          {busy ? "Saving…" : outcome === "failed" ? "Store failed fix in memory" : "Store verified fix in memory"}
        </button>
        {!verified ? <span className="text-xs text-slate-500">Tick the confirmation box to enable saving.</span> : null}
      </div>
    </form>
  );
}

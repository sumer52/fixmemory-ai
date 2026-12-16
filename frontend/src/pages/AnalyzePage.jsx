import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import Banner from "../components/Banner.jsx";
import ResultView from "../components/ResultView.jsx";

const ENVIRONMENTS = ["production", "staging", "development", "testing", "other"];
const SEVERITIES = ["critical", "high", "medium", "low"];

const EMPTY = {
  title: "",
  service: "",
  language: "",
  framework: "",
  dependency: "",
  version: "",
  environment: "production",
  severity: "high",
  description: "",
  error_logs: "",
  reporter: "",
};

function validate(form) {
  const errors = [];
  if (form.title.trim().length < 3) errors.push("Title must be at least 3 characters.");
  if (form.service.trim().length < 1) errors.push("Service name is required.");
  if (form.description.trim().length < 10 && form.error_logs.trim().length < 10) {
    errors.push("Add a description or error logs (at least 10 characters).");
  }
  return errors;
}

export default function AnalyzePage({ config, onDataChanged }) {
  const [form, setForm] = useState(EMPTY);
  const [useMemory, setUseMemory] = useState(true);
  const [samples, setSamples] = useState([]);
  const [sampleId, setSampleId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .samples()
      .then((data) => {
        if (active) setSamples(Array.isArray(data.items) ? data.items : []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  function update(field) {
    return (event) => setForm((current) => ({ ...current, [field]: event.target.value }));
  }

  function loadSample(id) {
    setSampleId(id);
    const sample = samples.find((item) => String(item.id) === String(id));
    if (!sample) return;
    const incident = sample.incident || {};
    setForm({
      title: incident.title || sample.label || "",
      service: incident.service || "",
      language: incident.language || "",
      framework: incident.framework || "",
      dependency: incident.dependency || "",
      version: incident.version || "",
      environment: incident.environment || "production",
      severity: incident.severity || "high",
      description: incident.description || "",
      error_logs: incident.error_logs || "",
      reporter: "demo",
    });
    setError(null);
    setResult(null);
  }

  async function submit(event) {
    event.preventDefault();
    const errors = validate(form);
    if (errors.length > 0) {
      setError({ message: "Please fix the form.", details: errors });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const response = await api.analyze(form, useMemory);
      setResult(response);
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError({
        message: err.message || "Analysis failed.",
        details: err.details || [],
        canRetry: true,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,430px)_minmax(0,1fr)]">
        <form onSubmit={submit} className="card-pad h-fit space-y-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-50">Describe an incident</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              FixMemory recalls human-verified fixes and failed attempts from Hindsight before the model answers.
            </p>
          </div>

          {error ? (
            <Banner kind="error" title="Analysis did not run" details={error.details}>
              {error.message}
            </Banner>
          ) : null}

          <div>
            <label className="label" htmlFor="sample">
              Load a sample incident
            </label>
            <select id="sample" className="input" value={sampleId} onChange={(event) => loadSample(event.target.value)}>
              <option value="">— choose a demo incident —</option>
              {samples.map((sample) => (
                <option key={sample.id} value={sample.id}>
                  {sample.family ? `${sample.family} · ` : ""}
                  {sample.label}
                  {sample.has_forbidden_fix_case ? " (failed-fix case)" : ""}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="label" htmlFor="title">
              Incident title
            </label>
            <input id="title" className="input" value={form.title} maxLength={200} onChange={update("title")} placeholder="Checkout API timeouts after deploy" />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="service">
                Service
              </label>
              <input id="service" className="input" value={form.service} maxLength={100} onChange={update("service")} placeholder="checkout-api" />
            </div>
            <div>
              <label className="label" htmlFor="environment">
                Environment
              </label>
              <select id="environment" className="input" value={form.environment} onChange={update("environment")}>
                {ENVIRONMENTS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="language">
                Language
              </label>
              <input id="language" className="input" value={form.language} maxLength={50} onChange={update("language")} placeholder="JavaScript" />
            </div>
            <div>
              <label className="label" htmlFor="framework">
                Framework
              </label>
              <input id="framework" className="input" value={form.framework} maxLength={50} onChange={update("framework")} placeholder="Express" />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="dependency">
                Dependency
              </label>
              <input id="dependency" className="input" value={form.dependency} maxLength={100} onChange={update("dependency")} placeholder="pg" />
            </div>
            <div>
              <label className="label" htmlFor="version">
                Version
              </label>
              <input id="version" className="input" value={form.version} maxLength={50} onChange={update("version")} placeholder="18.17.0" />
            </div>
            <div>
              <label className="label" htmlFor="severity">
                Severity
              </label>
              <select id="severity" className="input" value={form.severity} onChange={update("severity")}>
                {SEVERITIES.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="label" htmlFor="description">
              Description
            </label>
            <textarea
              id="description"
              className="input min-h-[84px] resize-y"
              value={form.description}
              maxLength={4000}
              onChange={update("description")}
              placeholder="What changed? What do users see? When did it start?"
            />
          </div>

          <div>
            <label className="label" htmlFor="error_logs">
              Error logs
            </label>
            <textarea
              id="error_logs"
              className="input mono min-h-[120px] resize-y"
              value={form.error_logs}
              maxLength={20000}
              onChange={update("error_logs")}
              placeholder="Paste the stack trace or error output"
            />
          </div>

          <div>
            <label className="label" htmlFor="reporter">
              Reporter (optional)
            </label>
            <input id="reporter" className="input" value={form.reporter} maxLength={100} onChange={update("reporter")} placeholder="Your name or handle" />
          </div>

          <label className="flex items-start gap-2 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 text-sm text-slate-200">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-cyan-500" checked={useMemory} onChange={(event) => setUseMemory(event.target.checked)} />
            <span>
              Use Hindsight memory
              <span className="mt-0.5 block text-xs text-slate-400">
                Off = baseline mode. The model answers without any recalled memories.
              </span>
            </span>
          </label>

          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Analyzing…" : "Analyze incident"}
            </button>
            <button
              type="button"
              className="btn-ghost"
              disabled={busy}
              onClick={() => {
                setForm(EMPTY);
                setSampleId("");
                setResult(null);
                setError(null);
              }}
            >
              Clear
            </button>
            {busy ? <span className="self-center text-xs text-slate-400">Recall → reason → guardrail. This can take 10–30 seconds.</span> : null}
          </div>
          {config && !config.groq_configured ? (
            <Banner kind="warning" title="Groq is not configured on the server.">
              Analysis needs GROQ_API_KEY. Memory features still work.
            </Banner>
          ) : null}
        </form>

        <div className="min-w-0">
          {busy && !result ? (
            <div className="card-pad space-y-3">
              <div className="h-4 w-1/3 animate-pulse rounded bg-slate-800" />
              <div className="h-24 animate-pulse rounded bg-slate-800/70" />
              <div className="h-24 animate-pulse rounded bg-slate-800/50" />
              <p className="text-sm text-slate-400">Searching Hindsight memory for similar incidents…</p>
            </div>
          ) : null}

          {!busy && !result ? (
            <div className="card-pad border-dashed">
              <h3 className="text-base font-semibold text-slate-200">The result appears here</h3>
              <ol className="mt-3 space-y-2 text-sm text-slate-400">
                <li>
                  <span className="font-medium text-slate-200">1. Recall.</span> Hindsight finds past incidents with matching
                  errors, service and software version.
                </li>
                <li>
                  <span className="font-medium text-slate-200">2. Reason.</span> The model gets the incident and the recalled
                  memory sources. It cites each memory ID it uses.
                </li>
                <li>
                  <span className="font-medium text-slate-200">3. Guardrail.</span> A verified-failed fix for the same
                  environment and major version is blocked, even if the model suggests it again.
                </li>
                <li>
                  <span className="font-medium text-slate-200">4. Learn.</span> You confirm the real outcome. FixMemory stores
                  it in Hindsight with Retain for the next engineer.
                </li>
              </ol>
            </div>
          ) : null}

          {error && result ? (
            <div className="mb-4">
              <Banner kind="error" title="Last request failed" details={error.details}>
                {error.message}
              </Banner>
            </div>
          ) : null}

          {result ? <ResultView result={result} incidentId={result.incident_id} onFeedbackSaved={onDataChanged} /> : null}
        </div>
      </div>
    </div>
  );
}

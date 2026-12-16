import { useCallback, useEffect, useMemo, useState } from "react";
import { API_BASE, api } from "./lib/api.js";
import Badge, { Dot } from "./components/Badge.jsx";
import Banner from "./components/Banner.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import AnalyzePage from "./pages/AnalyzePage.jsx";
import IncidentsPage from "./pages/IncidentsPage.jsx";
import MemoryPage from "./pages/MemoryPage.jsx";
import PatternsPage from "./pages/PatternsPage.jsx";
import BenchmarkPage from "./pages/BenchmarkPage.jsx";

const TABS = [
  { id: "dashboard", label: "Dashboard", hint: "Overview" },
  { id: "analyze", label: "New Incident", hint: "Submit and analyze" },
  { id: "analysis", label: "AI Incident Analysis", hint: "Latest analysis results" },
  { id: "incidents", label: "Incident History", hint: "History and feedback" },
  { id: "memory", label: "Memory Explorer", hint: "Hindsight bank" },
  { id: "patterns", label: "Learning Analytics", hint: "Hindsight Reflect" },
  { id: "benchmark", label: "Benchmark Comparison", hint: "Memory on vs off" },
];

function tabFromHash() {
  const hash = window.location.hash.replace(/^#\/?/, "");
  return TABS.some((tab) => tab.id === hash) ? hash : "dashboard";
}

export default function App() {
  const [tab, setTab] = useState(tabFromHash);
  const [config, setConfig] = useState(null);
  const [health, setHealth] = useState(null);
  const [statusError, setStatusError] = useState(null);
  const [statusLoading, setStatusLoading] = useState(true);

  const loadStatus = useCallback(async () => {
    setStatusLoading(true);
    setStatusError(null);
    try {
      const [configData, healthData] = await Promise.all([api.config(), api.health()]);
      setConfig(configData);
      setHealth(healthData);
    } catch (err) {
      setConfig(null);
      setHealth(null);
      setStatusError(err.message || "Cannot reach the FixMemory API.");
    } finally {
      setStatusLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    const onHash = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function go(id) {
    setTab(id);
    if (window.location.hash !== `#/${id}`) window.location.hash = `#/${id}`;
  }

  const status = useMemo(() => {
    if (statusError) return { api: "down" };
    if (!health) return { api: "loading" };
    return {
      api: "up",
      hindsight: Boolean(config?.hindsight_configured),
      groq: Boolean(config?.groq_configured),
      storage: config?.storage_backend || health?.storage?.backend || "—",
      bank: config?.hindsight_bank_id || "—",
      model: config?.groq_model || "—",
    };
  }, [config, health, statusError]);

  const degraded = status.api === "up" && (!status.hindsight || !status.groq);

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur">
        <div className="mx-auto max-w-7xl px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button type="button" onClick={() => go("dashboard")} className="flex items-center gap-2.5 text-left">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-400 to-indigo-500 font-bold text-slate-950 shadow-lg shadow-cyan-500/20">
                FM
              </span>
              <span>
                <span className="block text-base font-semibold leading-tight text-white">FixMemory AI</span>
                <span className="block text-[11px] leading-tight text-slate-400">Incident memory that learns from verified fixes</span>
              </span>
            </button>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <Badge tone={status.api === "down" ? "rose" : status.api === "up" ? "emerald" : "slate"} title={`API: ${API_BASE}`}>
                <Dot tone={status.api === "down" ? "rose" : status.api === "up" ? "emerald" : "slate"} />
                API {status.api === "down" ? "unreachable" : status.api === "up" ? "connected" : "checking"}
              </Badge>
              <Badge tone={status.hindsight ? "emerald" : status.api === "up" ? "amber" : "slate"}>
                Hindsight {status.hindsight ? "connected" : status.api === "up" ? "not configured" : "—"}
              </Badge>
              <Badge tone={status.groq ? "emerald" : status.api === "up" ? "amber" : "slate"}>
                Groq {status.groq ? "connected" : status.api === "up" ? "not configured" : "—"}
              </Badge>
              <Badge tone="slate">storage: {status.storage}</Badge>
            </div>
          </div>

          <nav className="mt-3 flex flex-wrap gap-1 pb-1" aria-label="Main views">
            {TABS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => go(item.id)}
                title={item.hint}
                className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  tab === item.id ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-inset ring-cyan-500/40" : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                }`}
              >
                {item.label}
              </button>
            ))}
            <span className="ml-auto hidden items-center gap-3 self-center text-[11px] text-slate-500 lg:flex">
              <span>bank: {status.bank}</span>
              <span>model: {status.model}</span>
            </span>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
        {statusError ? (
          <div className="mb-5">
            <Banner
              kind="error"
              title="The FixMemory API is not reachable"
              action={
                <button type="button" className="btn-secondary" onClick={loadStatus} disabled={statusLoading}>
                  {statusLoading ? "Checking…" : "Retry"}
                </button>
              }
            >
              {statusError}
              <p className="mt-1 text-xs opacity-80">
                Expected API: <span className="mono">{API_BASE}</span>. For local dev, start the backend and set{" "}
                <span className="mono">VITE_API_BASE_URL</span> in <span className="mono">frontend/.env.local</span>.
              </p>
            </Banner>
          </div>
        ) : null}

        {degraded ? (
          <div className="mb-5">
            <Banner kind="warning" title="Some services are in a degraded state">
              {!status.hindsight
                ? "Hindsight is not configured, so analyses run without memory and Reflect is disabled. "
                : ""}
              {!status.groq ? "Groq is not configured, so new analyses cannot run. Memory views still work." : ""}
            </Banner>
          </div>
        ) : null}

        {tab === "dashboard" ? <DashboardPage onNavigate={go} /> : null}
        {tab === "analyze" || tab === "analysis" || tab === "new" ? <AnalyzePage config={config} onDataChanged={loadStatus} /> : null}
        {tab === "incidents" ? <IncidentsPage onDataChanged={loadStatus} /> : null}
        {tab === "memory" ? <MemoryPage onDataChanged={loadStatus} /> : null}
        {tab === "patterns" ? <PatternsPage /> : null}
        {tab === "benchmark" ? <BenchmarkPage /> : null}
      </main>

      <footer className="mx-auto max-w-7xl px-4 pb-8 pt-2 text-xs text-slate-500 sm:px-6">
        <p>
          Human verification is required before a fix counts as successful. Secrets in logs are redacted before storage or model
          calls. Demo data is synthetic.
        </p>
      </footer>
    </div>
  );
}

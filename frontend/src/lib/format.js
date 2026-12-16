export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function formatMs(value) {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  if (number >= 1000) return `${(number / 1000).toFixed(2)} s`;
  return `${Math.round(number)} ms`;
}

export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function pct(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "n/a";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

export function signedPct(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "n/a";
  const number = Number(value) * 100;
  return `${number >= 0 ? "+" : ""}${number.toFixed(1)} pts`;
}

export function shortId(value) {
  if (!value) return "—";
  const text = String(value);
  return text.length > 12 ? `${text.slice(0, 8)}…` : text;
}

export const MODE_META = {
  with_hindsight: { label: "Hindsight memory used", tone: "emerald" },
  without_hindsight: { label: "No memory (baseline)", tone: "slate" },
  hindsight_unavailable: { label: "Hindsight unavailable", tone: "amber" },
  hindsight_no_match: { label: "Hindsight found no match", tone: "sky" },
};

export const OUTCOME_META = {
  verified_success: { label: "Verified success", tone: "emerald" },
  verified_failed: { label: "Verified failed — do not repeat", tone: "rose" },
  partial: { label: "Partial result", tone: "amber" },
  unverified: { label: "Unverified", tone: "slate" },
};

export const COMPAT_META = {
  exact: { label: "Exact match", tone: "emerald" },
  compatible: { label: "Compatible", tone: "sky" },
  unknown: { label: "Unknown fit", tone: "slate" },
  mismatch: { label: "Different environment/version", tone: "amber" },
};

export const TONE_CLASSES = {
  emerald: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  rose: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  amber: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  sky: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  cyan: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  indigo: "border-indigo-500/30 bg-indigo-500/10 text-indigo-300",
  slate: "border-slate-600/40 bg-slate-700/30 text-slate-300",
};

export function truncate(value, max = 160) {
  const text = String(value || "");
  return text.length > max ? `${text.slice(0, max)}…` : text;
}

import { TONE_CLASSES } from "../lib/format.js";

export default function Badge({ tone = "slate", children, title, className = "" }) {
  const toneClass = TONE_CLASSES[tone] || TONE_CLASSES.slate;
  return (
    <span
      title={title}
      className={`inline-flex max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] font-medium ${toneClass} ${className}`}
    >
      {children}
    </span>
  );
}

export function Dot({ tone = "slate" }) {
  const color = {
    emerald: "bg-emerald-400",
    rose: "bg-rose-400",
    amber: "bg-amber-400",
    sky: "bg-sky-400",
    cyan: "bg-cyan-400",
    slate: "bg-slate-500",
  }[tone] || "bg-slate-500";
  return <span className={`inline-block h-2 w-2 rounded-full ${color}`} />;
}

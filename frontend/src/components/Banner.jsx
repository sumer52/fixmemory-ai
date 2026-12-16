const STYLES = {
  info: "border-sky-500/30 bg-sky-500/10 text-sky-100",
  warning: "border-amber-500/30 bg-amber-500/10 text-amber-100",
  error: "border-rose-500/40 bg-rose-500/10 text-rose-100",
  success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-100",
};

export default function Banner({ kind = "info", title, children, action, details = [] }) {
  const style = STYLES[kind] || STYLES.info;
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`rounded-lg border px-3 py-2.5 text-sm ${style}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          {title ? <p className="font-semibold">{title}</p> : null}
          {children ? <div className={title ? "mt-1 opacity-90" : "opacity-90"}>{children}</div> : null}
          {details && details.length > 0 ? (
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs opacity-90">
              {details.slice(0, 8).map((item, index) => (
                <li key={index}>{typeof item === "string" ? item : JSON.stringify(item)}</li>
              ))}
            </ul>
          ) : null}
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>
    </div>
  );
}

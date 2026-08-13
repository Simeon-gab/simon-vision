// Stat tile per the dataviz contract: label (sentence case, no colon),
// semibold proportional value, optional signed delta. Text wears text
// tokens, never a series color.

export function StatTile({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail?: string;
  tone?: "good" | "critical";
}) {
  return (
    <div className="card px-5 py-4 flex flex-col gap-1 min-w-0">
      <div className="text-sm text-ink-2">{label}</div>
      <div className="text-3xl font-semibold text-ink-1 flex items-baseline gap-2">
        {value}
        {tone && (
          <span
            className="text-sm font-medium"
            style={{ color: tone === "good" ? "var(--delta-good)" : "var(--status-critical)" }}
          >
            {tone === "good" ? "✓" : "▲"}
          </span>
        )}
      </div>
      {detail && <div className="text-xs text-ink-muted">{detail}</div>}
    </div>
  );
}

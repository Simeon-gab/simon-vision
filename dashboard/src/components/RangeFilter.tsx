// Date-range presets — one row above the charts (dataviz interaction rules).
// Server component: presets are plain links driving the ?range= search param.

import Link from "next/link";
import type { DateRange } from "@/lib/types";

export function RangeFilter({
  current,
  options,
  path,
}: {
  current: DateRange;
  options: { value: DateRange; label: string }[];
  path: "/" | "/trends";
}) {
  return (
    <div className="card p-0.5 flex items-center text-sm" role="group" aria-label="Date range">
      {options.map((o) => (
        <Link
          key={o.value}
          href={{ pathname: path, query: o.value === options[0].value ? {} : { range: o.value } }}
          aria-current={o.value === current ? "true" : undefined}
          className="px-3 py-1 rounded-[10px] transition-colors"
          style={
            o.value === current
              ? { background: "var(--series-1-track)", color: "var(--ink-1)", fontWeight: 500 }
              : { color: "var(--ink-2)" }
          }
        >
          {o.label}
        </Link>
      ))}
    </div>
  );
}

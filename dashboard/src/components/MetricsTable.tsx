// Accessible table view of the hourly rollups — the dataviz "table view
// exists" requirement. Tabular figures: these are aligned columns.

import type { HourlyMetric } from "@/lib/types";

const pct = (v: number) => `${Math.round(v * 100)}%`;

export function MetricsTable({ hourly }: { hourly: HourlyMetric[] }) {
  return (
    <details className="mt-3">
      <summary className="text-sm text-ink-2 cursor-pointer hover:text-ink-1">
        View as table
      </summary>
      <div className="overflow-x-auto mt-2">
        <table className="w-full text-sm tabular-nums">
          <thead>
            <tr className="text-left text-ink-muted border-b" style={{ borderColor: "var(--grid)" }}>
              <th className="py-1.5 pr-4 font-normal">Hour</th>
              <th className="py-1.5 pr-4 font-normal text-right">Visitors</th>
              <th className="py-1.5 pr-4 font-normal text-right">Avg dwell</th>
              <th className="py-1.5 pr-4 font-normal text-right">Counter reach</th>
              <th className="py-1.5 pr-4 font-normal text-right">Walkout</th>
              <th className="py-1.5 font-normal text-right">Anomalies</th>
            </tr>
          </thead>
          <tbody className="text-ink-1">
            {hourly.map((h) => (
              <tr key={h.hour} className="border-b" style={{ borderColor: "var(--grid)" }}>
                <td className="py-1.5 pr-4">{h.hour.slice(11, 16)}</td>
                <td className="py-1.5 pr-4 text-right">{h.traffic_in}</td>
                <td className="py-1.5 pr-4 text-right">{Math.round(h.avg_dwell_s / 60)} min</td>
                <td className="py-1.5 pr-4 text-right">{pct(h.counter_reach_rate)}</td>
                <td className="py-1.5 pr-4 text-right">{pct(h.walkout_rate)}</td>
                <td className="py-1.5 text-right">{h.anomalies}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

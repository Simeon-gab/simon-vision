// Table view of daily rollups — the accessible companion to day-level charts.

import type { DailyMetric } from "@/lib/types";
import { fullDay } from "@/lib/format";

const pct = (v: number) => `${Math.round(v * 100)}%`;

export function DailyTable({ daily }: { daily: DailyMetric[] }) {
  return (
    <details className="mt-3">
      <summary className="text-sm text-ink-2 cursor-pointer hover:text-ink-1">
        View as table
      </summary>
      <div className="overflow-x-auto mt-2 max-h-72 overflow-y-auto">
        <table className="w-full text-sm tabular-nums">
          <thead>
            <tr className="text-left text-ink-muted border-b" style={{ borderColor: "var(--grid)" }}>
              <th className="py-1.5 pr-4 font-normal">Day</th>
              <th className="py-1.5 pr-4 font-normal text-right">Visitors</th>
              <th className="py-1.5 pr-4 font-normal text-right">Avg dwell</th>
              <th className="py-1.5 pr-4 font-normal text-right">Counter reach</th>
              <th className="py-1.5 pr-4 font-normal text-right">Walkout</th>
              <th className="py-1.5 font-normal text-right">Anomalies</th>
            </tr>
          </thead>
          <tbody className="text-ink-1">
            {daily.map((d) => (
              <tr key={d.date} className="border-b" style={{ borderColor: "var(--grid)" }}>
                <td className="py-1.5 pr-4">{fullDay(d.date)}</td>
                <td className="py-1.5 pr-4 text-right">{d.traffic_in}</td>
                <td className="py-1.5 pr-4 text-right">
                  {d.traffic_in ? `${Math.round(d.avg_dwell_s / 60)} min` : "–"}
                </td>
                <td className="py-1.5 pr-4 text-right">
                  {d.traffic_in ? pct(d.counter_reach_rate) : "–"}
                </td>
                <td className="py-1.5 pr-4 text-right">
                  {d.traffic_in ? pct(d.walkout_rate) : "–"}
                </td>
                <td className="py-1.5 text-right">{d.anomalies}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

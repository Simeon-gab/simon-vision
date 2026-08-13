"use client";

// Zone attention — horizontal bars, one series (total dwell magnitude).
// Value at the bar tip in ink; hover reveals visits + avg dwell.

import { useState } from "react";

export interface ZoneStat {
  zone: string;
  totalMin: number;
  visits: number;
  avgDwellS: number;
}

const fmtDwell = (min: number) =>
  min >= 180 ? `${Math.round(min / 60).toLocaleString("en")} h` : `${min} min`;

export function ZoneAttention({ zones }: { zones: ZoneStat[] }) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(1, ...zones.map((z) => z.totalMin));

  return (
    <div className="flex flex-col gap-2.5 mt-2 select-none">
      {zones.map((z) => (
        <div
          key={z.zone}
          className="relative grid grid-cols-[7.5rem_1fr] items-center gap-3 cursor-default"
          onMouseEnter={() => setHover(z.zone)}
          onMouseLeave={() => setHover(null)}
        >
          <div className="text-sm text-ink-2 truncate text-right">{z.zone}</div>
          <div className="flex items-center gap-2 min-w-0">
            <div
              className="h-4 rounded-r-[4px] transition-opacity"
              style={{
                width: `${(z.totalMin / max) * 100}%`,
                minWidth: 2,
                background: "var(--series-1)",
                opacity: hover === null || hover === z.zone ? 1 : 0.45,
              }}
            />
            <span className="text-xs font-medium text-ink-1 whitespace-nowrap tabular-nums">
              {fmtDwell(z.totalMin)}
            </span>
          </div>
          {hover === z.zone && (
            <div className="absolute left-32 bottom-full mb-1 px-2 py-1 rounded-md text-xs whitespace-nowrap z-10 card shadow-sm">
              <span className="font-medium text-ink-1">{z.visits} visits</span>{" "}
              <span className="text-ink-2">· avg {Math.round(z.avgDwellS / 60)} min each</span>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

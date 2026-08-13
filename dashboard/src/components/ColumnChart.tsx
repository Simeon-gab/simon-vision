"use client";

// Single-series column chart (magnitude over an ordered axis — hours or days).
// Dataviz specs: ≤24px columns, 4px rounded cap / square baseline, hairline
// solid gridlines, one direct label on the peak, per-mark hover tooltip
// (hit target = full column slot), single series → no legend.

import { useState } from "react";

export interface ColumnPoint {
  label: string; // axis label, e.g. "09" or "Aug 05"
  full: string; // tooltip label, e.g. "09:00" or "Tue, Aug 05"
  value: number;
}

function niceTicks(max: number): number[] {
  const step =
    max <= 10 ? 2 : max <= 25 ? 5 : max <= 50 ? 10 : max <= 100 ? 20 : max <= 250 ? 50 : 100;
  const top = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);
  return ticks;
}

export function ColumnChart({
  points,
  unit,
  xLabelEvery = 1,
}: {
  points: ColumnPoint[];
  unit: string;
  xLabelEvery?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...points.map((p) => p.value));
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1];
  const peak = points.reduce((a, p, i) => (p.value > points[a].value ? i : a), 0);

  return (
    <div className="select-none">
      <div className="relative h-56 mt-6">
        {ticks.map((t) => (
          <div
            key={t}
            className="absolute left-0 right-0 flex items-center gap-2"
            style={{ bottom: `${(t / top) * 100}%` }}
          >
            <span className="text-[10px] text-ink-muted w-7 text-right tabular-nums -translate-y-1/2">
              {t}
            </span>
            <div
              className="flex-1 h-px"
              style={{ background: t === 0 ? "var(--baseline)" : "var(--grid)" }}
            />
          </div>
        ))}

        <div className="absolute inset-0 left-9 flex items-end">
          {points.map((p, i) => (
            <div
              key={i}
              className="relative flex-1 h-full flex justify-center items-end cursor-default min-w-0"
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              {(i === peak || hover === i) && (
                <div
                  className="absolute text-xs font-medium text-ink-1 -translate-y-1 whitespace-nowrap"
                  style={{ bottom: `${(p.value / top) * 100}%` }}
                >
                  {p.value}
                </div>
              )}
              <div
                className="w-full max-w-[24px] min-w-[2px] mx-px rounded-t-[4px] transition-opacity"
                style={{
                  height: `${(p.value / top) * 100}%`,
                  background: "var(--series-1)",
                  opacity: hover === null || hover === i ? 1 : 0.45,
                }}
              />
              {hover === i && (
                <div
                  className={`absolute bottom-full mb-1 px-2 py-1 rounded-md text-xs whitespace-nowrap z-10 card shadow-sm ${
                    i < 2 ? "left-0" : i > points.length - 3 ? "right-0" : ""
                  }`}
                  role="status"
                >
                  <span className="text-ink-2">{p.full}</span>{" "}
                  <span className="font-medium text-ink-1">
                    {p.value} {unit}
                  </span>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="flex ml-9 mt-1">
        {points.map((p, i) => (
          <div key={i} className="flex-1 text-center text-[10px] text-ink-muted min-w-0">
            {i % xLabelEvery === 0 && <span className="whitespace-nowrap">{p.label}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

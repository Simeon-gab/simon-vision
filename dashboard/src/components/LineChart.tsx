"use client";

// Line chart for trends. Dataviz specs: 2px lines with round join/cap,
// ≥8px end markers with a 2px surface ring, hairline solid gridlines,
// crosshair + shared tooltip on hover (the default for line charts),
// legend for ≥2 series plus direct end labels, series identity carried by
// a colored key beside ink text — never by coloring the text itself.

import { useEffect, useRef, useState } from "react";

export interface LineSeries {
  name: string;
  color: string; // CSS var reference, e.g. "var(--series-1)"
  values: (number | null)[]; // aligned to labels
}

const H = 220;
const PAD_L = 34;
const PAD_R = 8;
const PAD_T = 8;
const PAD_B = 4;

function niceTicks(max: number, pct: boolean): number[] {
  const step = pct
    ? 25
    : max <= 10 ? 2 : max <= 25 ? 5 : max <= 50 ? 10 : max <= 100 ? 20 : max <= 250 ? 50 : 100;
  const top = Math.min(pct ? 100 : Infinity, Math.max(step, Math.ceil(max / step) * step));
  const ticks = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);
  return ticks;
}

export function LineChart({
  labels,
  fullLabels,
  series,
  unit,
  percent = false,
  xLabelEvery = 1,
}: {
  labels: string[];
  fullLabels: string[];
  series: LineSeries[];
  unit: string;
  percent?: boolean;
  xLabelEvery?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);

  // Pixel-true coordinate system: viewBox width tracks the rendered width,
  // so text stays undistorted, circles stay round, and the SVG never
  // letterboxes away from the HTML x-axis labels below it.
  const [W, setW] = useState(600);
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0].contentRect.width;
      if (w > 0) setW(w);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const allValues = series.flatMap((s) => s.values).filter((v): v is number => v != null);
  const ticks = niceTicks(Math.max(1, ...allValues), percent);
  const top = ticks[ticks.length - 1];
  const n = labels.length;

  const x = (i: number) => PAD_L + (n <= 1 ? 0 : (i / (n - 1)) * (W - PAD_L - PAD_R));
  const y = (v: number) => PAD_T + (1 - v / top) * (H - PAD_T - PAD_B);

  const path = (values: (number | null)[]) =>
    values
      .map((v, i) => (v == null ? "" : `${i === 0 || values[i - 1] == null ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`))
      .join(" ");

  function onMove(e: React.PointerEvent) {
    const r = svgRef.current!.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.round(((px - PAD_L) / (W - PAD_L - PAD_R)) * (n - 1));
    setHover(Math.min(n - 1, Math.max(0, i)));
  }

  const fmt = (v: number) => (percent ? `${Math.round(v)}%` : `${v}`);

  return (
    <div className="select-none">
      {series.length >= 2 && (
        <div className="flex gap-4 mt-1">
          {series.map((s) => (
            <span key={s.name} className="flex items-center gap-1.5 text-xs text-ink-2">
              <span className="w-3 h-0.5 rounded" style={{ background: s.color }} aria-hidden />
              {s.name}
            </span>
          ))}
        </div>
      )}

      <div className="relative mt-2">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="none"
          className="w-full touch-none"
          style={{ height: H }}
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
        >
          {/* gridlines + ticks */}
          {ticks.map((t) => (
            <g key={t}>
              <text
                x={PAD_L - 6}
                y={y(t) + 3}
                textAnchor="end"
                fontSize={9}
                fill="var(--ink-muted)"
              >
                {fmt(t)}
              </text>
              <line
                x1={PAD_L}
                x2={W - PAD_R}
                y1={y(t)}
                y2={y(t)}
                stroke={t === 0 ? "var(--baseline)" : "var(--grid)"}
                strokeWidth={1}
                vectorEffect="non-scaling-stroke"
              />
            </g>
          ))}

          {/* crosshair */}
          {hover != null && (
            <line
              x1={x(hover)}
              x2={x(hover)}
              y1={PAD_T}
              y2={H - PAD_B}
              stroke="var(--baseline)"
              strokeWidth={1}
              vectorEffect="non-scaling-stroke"
            />
          )}

          {series.map((s) => (
            <g key={s.name}>
              <path
                d={path(s.values)}
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
                vectorEffect="non-scaling-stroke"
              />
              {/* end marker: ≥8px, surface ring */}
              {s.values[n - 1] != null && (
                <circle
                  cx={x(n - 1)}
                  cy={y(s.values[n - 1]!)}
                  r={4}
                  fill={s.color}
                  stroke="var(--surface-1)"
                  strokeWidth={2}
                />
              )}
              {/* hover markers */}
              {hover != null && s.values[hover] != null && (
                <circle
                  cx={x(hover)}
                  cy={y(s.values[hover]!)}
                  r={4}
                  fill={s.color}
                  stroke="var(--surface-1)"
                  strokeWidth={2}
                />
              )}
            </g>
          ))}
        </svg>

        {/* shared tooltip */}
        {hover != null && (
          <div
            className="absolute top-0 px-2 py-1 rounded-md text-xs whitespace-nowrap card shadow-sm pointer-events-none"
            style={
              hover / (n - 1) < 0.5
                ? { left: `${(x(hover) / W) * 100}%`, marginLeft: 8 }
                : { right: `${100 - (x(hover) / W) * 100}%`, marginRight: 8 }
            }
            role="status"
          >
            <div className="text-ink-2">{fullLabels[hover]}</div>
            {series.map((s) => (
              <div key={s.name} className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full" style={{ background: s.color }} aria-hidden />
                <span className="text-ink-1 font-medium">
                  {s.values[hover] == null ? "–" : fmt(s.values[hover]!)}
                </span>
                {series.length > 1 && <span className="text-ink-muted">{s.name}</span>}
                {series.length === 1 && <span className="text-ink-muted">{unit}</span>}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex mt-1" style={{ marginLeft: PAD_L, marginRight: PAD_R }}>
        {labels.map((l, i) => (
          <div key={i} className="flex-1 text-center text-[10px] text-ink-muted min-w-0">
            {i % xLabelEvery === 0 && <span className="whitespace-nowrap">{l}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

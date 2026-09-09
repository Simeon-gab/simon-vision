"use client";

// Weekday x hour heatmap (magnitude on a grid -> sequential, one hue).
// Dataviz specs: single blue ramp light->dark mixed toward the surface so
// "near zero" recedes; zero cells stay on the surface with a hairline;
// per-cell hover tooltip; one direct label on the max cell; text wears
// text tokens; a table view is always available.

import { useState } from "react";

export interface HeatmapProps {
  rows: string[]; // e.g. Mon..Sun
  cols: string[]; // e.g. "09".."18"
  colsFull: string[]; // e.g. "09:00"
  /** values[row][col]; null = no data for that slot */
  values: (number | null)[][];
  unit: string;
  /** Optional secondary value shown in the tooltip, same shape as values. */
  secondary?: (number | null)[][];
  secondaryUnit?: string;
}

// Sequential ramp: percentage of series hue mixed into the surface.
const STEPS = [10, 22, 36, 52, 70, 88, 100];

function stepFor(v: number, max: number): number {
  if (v <= 0 || max <= 0) return -1;
  const t = v / max;
  return Math.min(STEPS.length - 1, Math.floor(t * STEPS.length - 1e-9));
}

export function Heatmap({ rows, cols, colsFull, values, unit, secondary, secondaryUnit }: HeatmapProps) {
  const [hover, setHover] = useState<{ r: number; c: number } | null>(null);
  let max = 0;
  let peak: { r: number; c: number } | null = null;
  values.forEach((row, r) =>
    row.forEach((v, c) => {
      if (v !== null && v > max) {
        max = v;
        peak = { r, c };
      }
    }),
  );

  return (
    <div className="select-none">
      <div className="overflow-x-auto">
        <div
          className="grid gap-[2px] min-w-[520px]"
          style={{ gridTemplateColumns: `3rem repeat(${cols.length}, minmax(0, 1fr))` }}
        >
          <div />
          {cols.map((c) => (
            <div key={c} className="text-[10px] text-ink-muted text-center tabular-nums pb-1">
              {c}
            </div>
          ))}
          {rows.map((label, r) => (
            <RowCells
              key={label}
              label={label}
              r={r}
              row={values[r]}
              max={max}
              peak={peak}
              hover={hover}
              setHover={setHover}
              colsFull={colsFull}
              unit={unit}
              secondary={secondary?.[r]}
              secondaryUnit={secondaryUnit}
            />
          ))}
        </div>
      </div>

      <div className="flex items-center gap-2 mt-3 text-[10px] text-ink-muted">
        <span>0</span>
        <div className="flex gap-[2px]">
          {STEPS.map((s) => (
            <span
              key={s}
              className="w-4 h-2.5 rounded-[2px]"
              style={{ background: `color-mix(in oklab, var(--series-1) ${s}%, var(--surface-1))` }}
            />
          ))}
        </div>
        <span>
          {max} {unit}
        </span>
      </div>

      <details className="mt-3">
        <summary className="text-sm text-ink-2 cursor-pointer">View as table</summary>
        <div className="overflow-x-auto mt-2">
          <table className="text-xs tabular-nums">
            <thead>
              <tr>
                <th className="text-left text-ink-muted font-normal pr-3 py-1"></th>
                {colsFull.map((c) => (
                  <th key={c} className="text-right text-ink-muted font-normal px-2 py-1">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((label, r) => (
                <tr key={label} className="border-t" style={{ borderColor: "var(--border)" }}>
                  <td className="text-ink-2 pr-3 py-1">{label}</td>
                  {values[r].map((v, c) => (
                    <td key={c} className="text-right text-ink-1 px-2 py-1">
                      {v === null ? "–" : v}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

function RowCells({
  label,
  r,
  row,
  max,
  peak,
  hover,
  setHover,
  colsFull,
  unit,
  secondary,
  secondaryUnit,
}: {
  label: string;
  r: number;
  row: (number | null)[];
  max: number;
  peak: { r: number; c: number } | null;
  hover: { r: number; c: number } | null;
  setHover: (h: { r: number; c: number } | null) => void;
  colsFull: string[];
  unit: string;
  secondary?: (number | null)[];
  secondaryUnit?: string;
}) {
  return (
    <>
      <div className="text-xs text-ink-2 flex items-center">{label}</div>
      {row.map((v, c) => {
        const step = v === null ? -1 : stepFor(v, max);
        const isHover = hover?.r === r && hover?.c === c;
        const isPeak = peak?.r === r && peak?.c === c;
        const bg =
          step < 0
            ? "transparent"
            : `color-mix(in oklab, var(--series-1) ${STEPS[step]}%, var(--surface-1))`;
        // Ink flips to light on the dark end of the ramp.
        const inkOnCell = step >= 4 ? "#fff" : "var(--ink-1)";
        return (
          <div
            key={c}
            className="relative h-8 rounded-[3px] cursor-default"
            style={{
              background: bg,
              boxShadow: v === null || v <= 0 ? "inset 0 0 0 1px var(--border)" : undefined,
              outline: isHover ? "2px solid var(--surface-1)" : undefined,
              outlineOffset: -1,
            }}
            onMouseEnter={() => setHover({ r, c })}
            onMouseLeave={() => setHover(null)}
          >
            {(isPeak || isHover) && v !== null && (
              <span
                className="absolute inset-0 grid place-items-center text-[11px] font-medium tabular-nums"
                style={{ color: inkOnCell }}
              >
                {v}
              </span>
            )}
            {isHover && (
              <div
                className={`absolute bottom-full mb-1 px-2 py-1 rounded-md text-xs whitespace-nowrap z-10 card shadow-sm ${
                  c < 2 ? "left-0" : c > row.length - 3 ? "right-0" : "left-1/2 -translate-x-1/2"
                }`}
                role="status"
              >
                <span className="text-ink-2">
                  {label} {colsFull[c]}
                </span>{" "}
                <span className="font-medium text-ink-1">
                  {v === null ? "no data" : `${v} ${unit}`}
                </span>
                {secondary && secondary[c] !== null && secondary[c] !== undefined && (
                  <span className="text-ink-2">
                    {" "}
                    · peak {secondary[c]} {secondaryUnit}
                  </span>
                )}
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

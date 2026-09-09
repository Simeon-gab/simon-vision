import { getDashboardData } from "@/lib/data";
import type { WeekPatternCell } from "@/lib/types";
import { StatTile } from "@/components/StatTile";
import { ColumnChart, type ColumnPoint } from "@/components/ColumnChart";
import { Heatmap } from "@/components/Heatmap";
import { StatusStrip } from "@/components/StatusStrip";

export const dynamic = "force-dynamic";
export const metadata = { title: "Occupancy — SIMON Vision" };

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const hh = (h: number) => String(h).padStart(2, "0");

/** Hours worth showing: from the first to the last hour with any footfall in the pattern. */
function hourWindow(cells: WeekPatternCell[]): [number, number] {
  const busy = cells.filter((c) => c.avg_visitors > 0).map((c) => c.hour);
  if (!busy.length) return [8, 19];
  return [Math.min(...busy), Math.max(...busy)];
}

export default async function OccupancyPage() {
  const data = await getDashboardData();

  // ---- today: peak occupancy per hour ----
  const points: ColumnPoint[] = data.hourly.map((h) => ({
    label: h.hour.slice(11, 13),
    full: h.hour.slice(11, 16),
    value: h.peak_occupancy ?? 0,
  }));
  const peakToday = Math.max(0, ...data.hourly.map((h) => h.peak_occupancy ?? 0));
  const busiest = data.hourly.reduce<(typeof data.hourly)[number] | null>(
    (a, h) => (a === null || h.traffic_in > a.traffic_in ? h : a),
    null,
  );
  const openHours = data.hourly.filter((h) => h.traffic_in > 0);
  const avgPerHour = openHours.length
    ? Math.round(openHours.reduce((n, h) => n + h.traffic_in, 0) / openHours.length)
    : 0;

  // ---- 30 days: weekday x hour pattern ----
  const [h0, h1] = hourWindow(data.weekPattern);
  const cols = Array.from({ length: h1 - h0 + 1 }, (_, i) => h0 + i);
  const byKey = new Map(data.weekPattern.map((c) => [`${c.weekday}-${c.hour}`, c]));
  const values = WEEKDAYS.map((_, wd) =>
    cols.map((h) => byKey.get(`${wd}-${h}`)?.avg_visitors ?? null),
  );
  const peaks = WEEKDAYS.map((_, wd) =>
    cols.map((h) => byKey.get(`${wd}-${h}`)?.max_peak_occupancy ?? null),
  );
  const weekdayTotals = WEEKDAYS.map((_, wd) =>
    data.weekPattern.filter((c) => c.weekday === wd).reduce((n, c) => n + c.avg_visitors, 0),
  );
  const busiestDay = weekdayTotals.some((t) => t > 0)
    ? WEEKDAYS[weekdayTotals.indexOf(Math.max(...weekdayTotals))]
    : "–";
  const hasPattern = data.weekPattern.some((c) => c.avg_visitors > 0);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-1">Occupancy</h1>
          <p className="text-sm text-ink-2">
            How many people are on the floor at once, and when the week is busy
            {data.demo && " · demo data (Supabase not configured)"}
          </p>
        </div>
        <StatusStrip heartbeats={data.heartbeats} />
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatTile label="Peak occupancy today" value={String(peakToday)} detail="visitors at once" />
        <StatTile
          label="Busiest hour today"
          value={busiest && busiest.traffic_in > 0 ? busiest.hour.slice(11, 16) : "–"}
          detail={busiest && busiest.traffic_in > 0 ? `${busiest.traffic_in} visitors arrived` : "no traffic yet"}
        />
        <StatTile label="Avg per open hour" value={String(avgPerHour)} detail="visitors arriving" />
        <StatTile label="Busiest weekday" value={busiestDay} detail="last 30 days" />
      </div>

      <section className="card p-5">
        <h2 className="text-sm font-medium text-ink-1">Peak occupancy per hour, today</h2>
        <p className="text-xs text-ink-muted">Most visitors on site at the same moment within each hour. Staff excluded.</p>
        {points.length ? (
          <ColumnChart points={points} unit="on site" />
        ) : (
          <p className="text-sm text-ink-muted mt-4">No rollups for today yet.</p>
        )}
      </section>

      <section className="card p-5">
        <h2 className="text-sm font-medium text-ink-1">Weekly pattern, last 30 days</h2>
        <p className="text-xs text-ink-muted mb-4">
          Average visitors arriving per hour by weekday. Hover a cell for the peak occupancy seen in that slot.
        </p>
        {hasPattern ? (
          <Heatmap
            rows={WEEKDAYS}
            cols={cols.map(hh)}
            colsFull={cols.map((h) => `${hh(h)}:00`)}
            values={values}
            unit="visitors/h"
            secondary={peaks}
            secondaryUnit="on site"
          />
        ) : (
          <p className="text-sm text-ink-muted">Not enough days of data yet. The pattern fills in as rollups accumulate.</p>
        )}
      </section>
    </div>
  );
}

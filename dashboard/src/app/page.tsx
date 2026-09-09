import { getDashboardData } from "@/lib/data";
import type { DailyMetric, DateRange, HourlyMetric } from "@/lib/types";
import { shortDay, fullDay } from "@/lib/format";
import { StatTile } from "@/components/StatTile";
import { ColumnChart, type ColumnPoint } from "@/components/ColumnChart";
import { ZoneAttention, type ZoneStat } from "@/components/ZoneAttention";
import { StatusStrip } from "@/components/StatusStrip";
import { MetricsTable } from "@/components/MetricsTable";
import { DailyTable } from "@/components/DailyTable";
import { RangeFilter } from "@/components/RangeFilter";
import { AlertsPanel } from "@/components/AlertsPanel";

export const dynamic = "force-dynamic";

interface Summary {
  visitors: number;
  avgDwellMin: number;
  reach: number;
  walkout: number;
  anomalies: number;
  staff: number;
  zones: ZoneStat[];
}

function summarize(rows: { traffic_in: number; avg_dwell_s: number; counter_reach_rate: number; walkout_rate: number; anomalies: number; staff_sessions?: number; zone_dwell: HourlyMetric["zone_dwell"] }[]): Summary {
  const visitors = rows.reduce((n, r) => n + r.traffic_in, 0);
  const staff = rows.reduce((n, r) => n + (r.staff_sessions ?? 0), 0);
  const w = (f: (r: (typeof rows)[number]) => number) =>
    visitors ? rows.reduce((n, r) => n + f(r) * r.traffic_in, 0) / visitors : 0;

  const zoneAgg = new Map<string, { totalS: number; visits: number }>();
  for (const r of rows) {
    for (const [zone, s] of Object.entries(r.zone_dwell)) {
      const cur = zoneAgg.get(zone) ?? { totalS: 0, visits: 0 };
      cur.totalS += s.avg_dwell_s * s.visits;
      cur.visits += s.visits;
      zoneAgg.set(zone, cur);
    }
  }
  const zones: ZoneStat[] = [...zoneAgg.entries()]
    .map(([zone, a]) => ({
      zone,
      totalMin: Math.round(a.totalS / 60),
      visits: a.visits,
      avgDwellS: a.visits ? a.totalS / a.visits : 0,
    }))
    .sort((a, b) => b.totalMin - a.totalMin);

  return {
    visitors,
    avgDwellMin: Math.round(w((r) => r.avg_dwell_s) / 60),
    reach: w((r) => r.counter_reach_rate),
    walkout: w((r) => r.walkout_rate),
    anomalies: rows.reduce((n, r) => n + r.anomalies, 0),
    staff,
    zones,
  };
}

const RANGES: { value: DateRange; label: string }[] = [
  { value: "today", label: "Today" },
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
];

export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<{ range?: string }>;
}) {
  const rangeParam = (await searchParams).range;
  const range: DateRange = rangeParam === "7d" || rangeParam === "30d" ? rangeParam : "today";

  const data = await getDashboardData();
  const days: DailyMetric[] = range === "7d" ? data.daily.slice(-7) : data.daily;
  const summary = range === "today" ? summarize(data.hourly) : summarize(days);

  const points: ColumnPoint[] =
    range === "today"
      ? data.hourly.map((h) => ({
          label: h.hour.slice(11, 13),
          full: h.hour.slice(11, 16),
          value: h.traffic_in,
        }))
      : days.map((d) => ({
          label: shortDay(d.date),
          full: fullDay(d.date),
          value: d.traffic_in,
        }));

  const rangeLabel = RANGES.find((r) => r.value === range)!.label.toLowerCase();

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-1">{data.siteName}</h1>
          <p className="text-sm text-ink-2">
            {range === "today" ? `Today, ${data.date}` : `Last ${rangeLabel}`}
            {data.demo && " · demo data (Supabase not configured)"}
          </p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <RangeFilter current={range} options={RANGES} path="/" />
          <StatusStrip heartbeats={data.heartbeats} />
        </div>
      </div>

      <AlertsPanel alerts={data.alerts} live={!data.demo} />

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatTile
          label={range === "today" ? "Visitors today" : "Visitors"}
          value={summary.visitors.toLocaleString("en")}
          detail="staff excluded"
        />
        <StatTile
          label="Staff sessions"
          value={summary.staff.toLocaleString("en")}
          detail="behind staff zones"
        />
        <StatTile label="Avg dwell" value={`${summary.avgDwellMin} min`} />
        <StatTile
          label="Counter reach"
          value={`${Math.round(summary.reach * 100)}%`}
          detail="reached the counter"
        />
        <StatTile
          label="Walkouts"
          value={`${Math.round(summary.walkout * 100)}%`}
          detail="left unengaged"
        />
        <StatTile
          label="Anomalies"
          value={String(summary.anomalies)}
          detail={summary.anomalies ? "after-hours / restricted" : `none ${rangeLabel}`}
          tone={summary.anomalies ? "critical" : "good"}
        />
      </div>

      <div className="grid lg:grid-cols-5 gap-4">
        <section className="card p-5 lg:col-span-3">
          <h2 className="text-sm font-medium text-ink-1">
            {range === "today" ? "Visitors per hour" : "Visitors per day"}
          </h2>
          <ColumnChart
            points={points}
            unit="visitors"
            xLabelEvery={range === "30d" ? 5 : 1}
          />
          {range === "today" ? (
            <MetricsTable hourly={data.hourly} />
          ) : (
            <DailyTable daily={days} />
          )}
        </section>

        <section className="card p-5 lg:col-span-2">
          <h2 className="text-sm font-medium text-ink-1">Zone attention</h2>
          <p className="text-xs text-ink-muted mb-1">
            Total visitor dwell, {rangeLabel}
          </p>
          <ZoneAttention zones={summary.zones} />
        </section>
      </div>
    </div>
  );
}

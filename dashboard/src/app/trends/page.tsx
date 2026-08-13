import { getDashboardData } from "@/lib/data";
import type { DateRange } from "@/lib/types";
import { shortDay, fullDay } from "@/lib/format";
import { LineChart } from "@/components/LineChart";
import { RangeFilter } from "@/components/RangeFilter";
import { DailyTable } from "@/components/DailyTable";

export const dynamic = "force-dynamic";
export const metadata = { title: "Trends — SIMON Vision" };

const RANGES: { value: DateRange; label: string }[] = [
  { value: "30d", label: "30 days" },
  { value: "7d", label: "7 days" },
];

export default async function TrendsPage({
  searchParams,
}: {
  searchParams: Promise<{ range?: string }>;
}) {
  const range: DateRange = (await searchParams).range === "7d" ? "7d" : "30d";
  const data = await getDashboardData();
  const days = range === "7d" ? data.daily.slice(-7) : data.daily;

  const labels = days.map((d) => shortDay(d.date));
  const fullLabels = days.map((d) => fullDay(d.date));
  const every = range === "7d" ? 1 : 5;
  // Closed days (no traffic) gap the rate/dwell lines instead of plunging to 0.
  const open = (v: number, d: (typeof days)[number]) => (d.traffic_in ? v : null);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink-1">Trends</h1>
          <p className="text-sm text-ink-2">
            Day-over-day movement of the rollup metrics
            {data.demo && " · demo data (Supabase not configured)"}
          </p>
        </div>
        <RangeFilter current={range} options={RANGES} path="/trends" />
      </div>

      <section className="card p-5">
        <h2 className="text-sm font-medium text-ink-1">Visitors per day</h2>
        <LineChart
          labels={labels}
          fullLabels={fullLabels}
          unit="visitors"
          xLabelEvery={every}
          series={[
            {
              name: "Visitors",
              color: "var(--series-1)",
              values: days.map((d) => d.traffic_in),
            },
          ]}
        />
        <DailyTable daily={days} />
      </section>

      <div className="grid lg:grid-cols-2 gap-4">
        <section className="card p-5">
          <h2 className="text-sm font-medium text-ink-1">Counter reach vs walkouts</h2>
          <p className="text-xs text-ink-muted">Share of visitors, per day</p>
          <LineChart
            labels={labels}
            fullLabels={fullLabels}
            unit="%"
            percent
            xLabelEvery={every}
            series={[
              {
                name: "Counter reach",
                color: "var(--series-1)",
                values: days.map((d) => open(d.counter_reach_rate * 100, d)),
              },
              {
                name: "Walkouts",
                color: "var(--series-2)",
                values: days.map((d) => open(d.walkout_rate * 100, d)),
              },
            ]}
          />
        </section>

        <section className="card p-5">
          <h2 className="text-sm font-medium text-ink-1">Average dwell</h2>
          <p className="text-xs text-ink-muted">Minutes per visit, per day</p>
          <LineChart
            labels={labels}
            fullLabels={fullLabels}
            unit="min"
            xLabelEvery={every}
            series={[
              {
                name: "Avg dwell",
                color: "var(--series-1)",
                values: days.map((d) => open(Math.round(d.avg_dwell_s / 60), d)),
              },
            ]}
          />
        </section>
      </div>
    </div>
  );
}

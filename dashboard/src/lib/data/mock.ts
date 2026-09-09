// Deterministic demo dataset — a plausible showroom day, shaped like the
// output of scripts/simulate.py + rollup.py. Used until Supabase is wired
// (NEXT_PUBLIC_SUPABASE_URL unset), and in tests/screenshots: same numbers
// every render, so nothing flickers between refreshes.

import type { CameraHeartbeat, DailyMetric, DashboardData, HourlyMetric, WeekPatternCell } from "../types";

// Small seeded PRNG (mulberry32) — deterministic, no deps.
function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const ZONES = ["e-bike-display", "bike-display", "spare-parts", "counter", "queue"];

// Relative footfall by weekday (Mon..Sun). Sunday closed.
const WEEK_SHAPE = [0.8, 0.75, 0.85, 0.9, 1.0, 1.15, 0];

function mockDaily(rand: () => number, today: Date): DailyMetric[] {
  const days: DailyMetric[] = [];
  for (let back = 29; back >= 0; back--) {
    const d = new Date(today);
    d.setDate(d.getDate() - back);
    const shape = WEEK_SHAPE[(d.getDay() + 6) % 7]; // JS getDay: 0=Sun
    // Gentle upward trend over the month + day-to-day noise.
    const trend = 1 + (29 - back) * 0.004;
    const traffic = Math.round(shape * trend * (150 + rand() * 40));
    const zone_dwell: DailyMetric["zone_dwell"] = {};
    for (const z of ZONES) {
      const visits = Math.max(0, Math.round(traffic * (0.25 + rand() * 0.4)));
      const avg =
        z === "queue" ? 50 + rand() * 70 : z === "counter" ? 70 + rand() * 110 : 60 + rand() * 180;
      zone_dwell[z] = { visits, avg_dwell_s: Math.round(avg) };
    }
    days.push({
      date: d.toISOString().slice(0, 10),
      traffic_in: traffic,
      avg_dwell_s: traffic ? Math.round(280 + rand() * 220) : 0,
      counter_reach_rate: traffic ? Number((0.26 + rand() * 0.16).toFixed(3)) : 0,
      walkout_rate: traffic ? Number((0.32 + rand() * 0.2).toFixed(3)) : 0,
      zone_dwell,
      anomalies: rand() < 0.12 ? 1 + Math.round(rand()) : 0,
    });
  }
  return days;
}

// Relative footfall by opening hour (09:00–18:00): quiet open, lunchtime
// bump, strong late-afternoon.
const HOUR_SHAPE = [0.35, 0.5, 0.7, 0.95, 0.8, 0.6, 0.75, 0.95, 1.0, 0.85];

export function getMockDashboardData(): DashboardData {
  const rand = rng(20260812);
  const today = new Date();
  const date = today.toISOString().slice(0, 10);

  const hourly: HourlyMetric[] = HOUR_SHAPE.map((shape, i) => {
    const hour = 9 + i;
    const traffic = Math.round(shape * 22 + rand() * 6);
    const reach = 0.25 + rand() * 0.2;
    const zone_dwell: HourlyMetric["zone_dwell"] = {};
    for (const z of ZONES) {
      const visits = Math.max(1, Math.round(traffic * (0.2 + rand() * 0.5)));
      const avg =
        z === "queue" ? 40 + rand() * 80 : z === "counter" ? 60 + rand() * 120 : 45 + rand() * 200;
      zone_dwell[z] = { visits, avg_dwell_s: Math.round(avg) };
    }
    return {
      hour: `${date}T${String(hour).padStart(2, "0")}:00:00`,
      traffic_in: traffic,
      unique_visitors: traffic,
      avg_dwell_s: Math.round(240 + rand() * 300),
      counter_reach_rate: Number(reach.toFixed(3)),
      walkout_rate: Number((0.3 + rand() * 0.25).toFixed(3)),
      queue_abandon_rate: Number((rand() * 0.15).toFixed(3)),
      zone_dwell,
      anomalies: 0,
      // Peak concurrency runs well below arrivals: people overlap ~3-6 at a time.
      peak_occupancy: Math.max(1, Math.round(traffic * (0.18 + rand() * 0.12))),
    };
  });

  // Weekday x hour pattern: same weekly and hourly shapes as the daily strip.
  const weekPattern: WeekPatternCell[] = [];
  for (let weekday = 0; weekday < 7; weekday++) {
    for (let i = 0; i < HOUR_SHAPE.length; i++) {
      const base = WEEK_SHAPE[weekday] * HOUR_SHAPE[i] * 22;
      weekPattern.push({
        weekday,
        hour: 9 + i,
        avg_visitors: WEEK_SHAPE[weekday] ? Number((base + rand() * 3).toFixed(1)) : 0,
        max_peak_occupancy: WEEK_SHAPE[weekday] ? Math.round(base * 0.3 + rand() * 2) : 0,
      });
    }
  }

  const now = new Date().toISOString();
  const heartbeats: CameraHeartbeat[] = [
    {
      camera_id: "cam-entrance",
      label: "entrance",
      ts: now,
      age_s: 0,
      fps: 7.8,
      buffer_depth: 12,
      status: "ok",
    },
    {
      camera_id: "cam-showroom",
      label: "showroom",
      ts: now,
      age_s: 0,
      fps: 6.9,
      buffer_depth: 3,
      status: "ok",
    },
  ];

  const daily = mockDaily(rand, today);
  // Keep "today" consistent between the daily strip and the hourly view.
  const last = daily[daily.length - 1];
  last.traffic_in = hourly.reduce((n, h) => n + h.traffic_in, 0);

  return { siteName: "Demo showroom", date, hourly, daily, heartbeats, weekPattern, alerts: [], demo: true };
}

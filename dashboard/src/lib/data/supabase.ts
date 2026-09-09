// Supabase provider — reads ROLLUPS ONLY (site_metrics_hourly,
// edge_heartbeats). Raw vision_events are never queried by the dashboard.
// Server-side only: uses the service key from env, never shipped to client.

import { createClient } from "@supabase/supabase-js";
import type { CameraHeartbeat, DailyMetric, DashboardData, HourlyMetric, WeekPatternCell } from "../types";

/** YYYY-MM-DD in the server's local timezone (site TZ on the edge box /
 *  dev machine). Never derive this from toISOString(): that is UTC, and for
 *  any site east of UTC it names *yesterday* at local midnight, which
 *  silently filtered today's rows out of the overview. */
function localDateKey(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Weekday x hour averages over the window. Days with no row for a slot
 *  count as zero visitors for that slot (closed or empty), so the average is
 *  "visitors you can expect at that hour on that weekday". */
export function weekPattern(hourly: HourlyMetric[], windowStart: Date, windowEnd: Date): WeekPatternCell[] {
  const daysPerWeekday = new Array<number>(7).fill(0);
  for (const d = new Date(windowStart); d <= windowEnd; d.setDate(d.getDate() + 1)) {
    daysPerWeekday[(d.getDay() + 6) % 7] += 1;
  }
  const sum = new Map<string, { visitors: number; peak: number }>();
  for (const h of hourly) {
    const dt = new Date(h.hour);
    const key = `${(dt.getDay() + 6) % 7}-${dt.getHours()}`;
    const cur = sum.get(key) ?? { visitors: 0, peak: 0 };
    cur.visitors += h.traffic_in;
    cur.peak = Math.max(cur.peak, h.peak_occupancy ?? 0);
    sum.set(key, cur);
  }
  return [...sum.entries()].map(([key, v]) => {
    const [weekday, hour] = key.split("-").map(Number);
    return {
      weekday,
      hour,
      avg_visitors: daysPerWeekday[weekday] ? Number((v.visitors / daysPerWeekday[weekday]).toFixed(1)) : 0,
      max_peak_occupancy: v.peak,
    };
  });
}

function aggregateDaily(hourly: HourlyMetric[]): DailyMetric[] {
  const byDay = new Map<string, HourlyMetric[]>();
  for (const h of hourly) {
    const day = localDateKey(new Date(h.hour));
    (byDay.get(day) ?? byDay.set(day, []).get(day)!).push(h);
  }
  return [...byDay.entries()].map(([date, rows]) => {
    const traffic = rows.reduce((n, r) => n + r.traffic_in, 0);
    const w = (f: (r: HourlyMetric) => number) =>
      traffic ? rows.reduce((n, r) => n + f(r) * r.traffic_in, 0) / traffic : 0;
    const zone_dwell: DailyMetric["zone_dwell"] = {};
    for (const r of rows) {
      for (const [z, s] of Object.entries(r.zone_dwell ?? {})) {
        const cur = zone_dwell[z] ?? { visits: 0, avg_dwell_s: 0 };
        const total = cur.avg_dwell_s * cur.visits + s.avg_dwell_s * s.visits;
        cur.visits += s.visits;
        cur.avg_dwell_s = cur.visits ? Math.round(total / cur.visits) : 0;
        zone_dwell[z] = cur;
      }
    }
    return {
      date,
      traffic_in: traffic,
      avg_dwell_s: Math.round(w((r) => r.avg_dwell_s)),
      counter_reach_rate: Number(w((r) => r.counter_reach_rate).toFixed(3)),
      walkout_rate: Number(w((r) => r.walkout_rate).toFixed(3)),
      zone_dwell,
      anomalies: rows.reduce((n, r) => n + r.anomalies, 0),
      staff_sessions: rows.reduce((n, r) => n + (r.staff_sessions ?? 0), 0),
    };
  });
}

export async function getSupabaseDashboardData(): Promise<DashboardData> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL!;
  const key = process.env.SUPABASE_SERVICE_KEY!;
  const siteId = process.env.SIMON_SITE_ID!;
  const db = createClient(url, key);

  const dayStart = new Date();
  dayStart.setHours(0, 0, 0, 0);
  const monthStart = new Date(dayStart);
  monthStart.setDate(monthStart.getDate() - 29);

  const [metrics, beats] = await Promise.all([
    db
      .from("site_metrics_hourly")
      .select("*")
      .eq("site_id", siteId)
      .gte("hour", monthStart.toISOString())
      .order("hour"),
    db
      .from("edge_heartbeats")
      .select("*")
      .eq("site_id", siteId)
      .order("ts", { ascending: false })
      .limit(20),
  ]);

  if (metrics.error) throw metrics.error;
  if (beats.error) throw beats.error;

  // Latest heartbeat per camera.
  const latest = new Map<string, CameraHeartbeat>();
  for (const b of beats.data ?? []) {
    if (!latest.has(b.camera_id)) {
      latest.set(b.camera_id, {
        camera_id: b.camera_id,
        label: b.camera_id?.slice(0, 8) ?? "camera",
        ts: b.ts,
        fps: b.fps,
        buffer_depth: b.buffer_depth ?? 0,
        status: b.status,
      });
    }
  }

  const all = (metrics.data ?? []) as HourlyMetric[];
  const todayKey = localDateKey(dayStart);

  return {
    siteName: process.env.SIMON_SITE_NAME ?? "Site",
    date: todayKey,
    hourly: all.filter((h) => localDateKey(new Date(h.hour)) === todayKey),
    daily: aggregateDaily(all),
    heartbeats: [...latest.values()],
    weekPattern: weekPattern(all, monthStart, dayStart),
    demo: false,
  };
}

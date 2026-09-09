// Supabase provider — reads ROLLUPS ONLY (site_metrics_hourly,
// edge_heartbeats). Raw vision_events are never queried by the dashboard.
// Server-side only: uses the service key from env, never shipped to client.

import { createClient } from "@supabase/supabase-js";
import type { Alert, CameraHeartbeat, DailyMetric, DashboardData, HeartbeatStatus, HourlyMetric, WeekPatternCell } from "../types";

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

/** A heartbeat older than this means the edge box is not talking, no matter
 *  what its last status said. Edge sends one every 60 s. */
export const HEARTBEAT_STALE_S = 180;

export function deriveStatus(reported: HeartbeatStatus | null, ageS: number | null): HeartbeatStatus {
  if (reported === null || ageS === null) return "no_heartbeat";
  if (ageS > HEARTBEAT_STALE_S) return "offline";
  return reported;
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

  const [metrics, beats, cams, openAlerts] = await Promise.all([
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
      .limit(50),
    db.from("cameras").select("camera_id,label,active").eq("site_id", siteId).order("created_at"),
    db
      .from("alerts")
      .select("alert_id,kind,severity,camera_id,opened_at,acknowledged_at")
      .eq("site_id", siteId)
      .is("resolved_at", null)
      .order("opened_at", { ascending: false })
      .limit(50),
  ]);
  if (openAlerts.error) throw openAlerts.error;

  if (metrics.error) throw metrics.error;
  if (beats.error) throw beats.error;
  if (cams.error) throw cams.error;

  // One chip per configured camera, joined to its latest heartbeat. A
  // camera that stopped reporting shows "offline" even if its last row
  // said "ok"; one that never reported shows "no_heartbeat".
  const now = Date.now();
  const latestBeat = new Map<string, NonNullable<typeof beats.data>[number]>();
  for (const b of beats.data ?? []) {
    if (b.camera_id && !latestBeat.has(b.camera_id)) latestBeat.set(b.camera_id, b);
  }
  const latest = new Map<string, CameraHeartbeat>();
  for (const c of (cams.data ?? []).filter((c) => c.active !== false)) {
    const b = latestBeat.get(c.camera_id);
    const ageS = b ? Math.max(0, Math.round((now - new Date(b.ts).getTime()) / 1000)) : null;
    latest.set(c.camera_id, {
      camera_id: c.camera_id,
      label: c.label ?? c.camera_id.slice(0, 8),
      ts: b?.ts ?? null,
      age_s: ageS,
      fps: b?.fps ?? null,
      buffer_depth: b?.buffer_depth ?? 0,
      status: deriveStatus(b ? (b.status as HeartbeatStatus) : null, ageS),
    });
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
    alerts: (openAlerts.data ?? []).map(
      (a): Alert => ({
        alert_id: a.alert_id,
        kind: a.kind,
        severity: a.severity,
        camera_label: a.camera_id ? (latest.get(a.camera_id)?.label ?? a.camera_id.slice(0, 8)) : null,
        opened_at: a.opened_at,
        acknowledged_at: a.acknowledged_at,
      }),
    ),
    demo: false,
  };
}

// Types mirror the rollup tables (site_metrics_hourly, edge_heartbeats).
// The dashboard reads rollups ONLY — never raw vision_events.

export interface ZoneDwellStat {
  visits: number;
  avg_dwell_s: number;
}

export interface HourlyMetric {
  hour: string; // ISO timestamp truncated to the hour, site-local
  traffic_in: number;
  unique_visitors: number;
  avg_dwell_s: number;
  counter_reach_rate: number; // 0..1
  walkout_rate: number; // 0..1
  queue_abandon_rate: number; // 0..1
  zone_dwell: Record<string, ZoneDwellStat>;
  anomalies: number;
  /** Staff presence (sessions classified as staff by zone dominance). Optional until 003 is applied. */
  staff_sessions?: number;
  staff_dwell_s?: number;
  /** Max visitors on site at once within the hour. Optional until 005 is applied. */
  peak_occupancy?: number;
}

/** Average visitors for one (weekday, hour) cell over the last 30 days. */
export interface WeekPatternCell {
  weekday: number; // 0 = Monday … 6 = Sunday (site-local)
  hour: number; // 0..23
  avg_visitors: number;
  /** Peak occupancy seen in that slot across the window. */
  max_peak_occupancy: number;
}

/** One day of rolled-up metrics (aggregated from site_metrics_hourly). */
export interface DailyMetric {
  date: string; // YYYY-MM-DD, site-local
  traffic_in: number;
  avg_dwell_s: number;
  counter_reach_rate: number; // 0..1
  walkout_rate: number; // 0..1
  zone_dwell: Record<string, ZoneDwellStat>;
  anomalies: number;
  /** Sessions classified as staff (excluded from traffic_in). Optional until 003 is applied. */
  staff_sessions?: number;
}

export type DateRange = "today" | "7d" | "30d";

/** Edge-reported statuses plus two derived server-side: "offline" = last
 *  heartbeat older than the stale threshold (box or link is dead, whatever
 *  it last claimed); "no_heartbeat" = camera configured, never reported. */
export type HeartbeatStatus = "ok" | "degraded" | "camera_down" | "sync_lag" | "offline" | "no_heartbeat";

export interface CameraHeartbeat {
  camera_id: string;
  label: string;
  ts: string | null; // ISO of the last heartbeat, null if none
  age_s: number | null; // seconds since that heartbeat
  fps: number | null;
  buffer_depth: number;
  status: HeartbeatStatus;
}

export type AlertKind = "camera_silent" | "camera_down" | "sync_lag" | "after_hours" | "restricted_zone";

export interface Alert {
  alert_id: string;
  kind: AlertKind;
  severity: "alert" | "critical";
  camera_label: string | null;
  opened_at: string; // ISO
  acknowledged_at: string | null;
}

export interface DashboardData {
  siteName: string;
  date: string; // YYYY-MM-DD, site-local
  /** Today, hour by hour. */
  hourly: HourlyMetric[];
  /** Last 30 days (oldest first, today last). Pages slice to the range. */
  daily: DailyMetric[];
  heartbeats: CameraHeartbeat[];
  /** Open alerts (resolved_at is null), newest first. Detected inside Supabase. */
  alerts: Alert[];
  /** Weekday x hour footfall pattern over the last 30 days (only slots with data). */
  weekPattern: WeekPatternCell[];
  /** True when served from the built-in demo dataset (no Supabase configured). */
  demo: boolean;
}

export const ZONE_TYPES = [
  "entrance",
  "exit",
  "display",
  "counter",
  "queue",
  "restricted",
  "loading",
  "staff", // staff-only floor: sessions dominated by it are excluded from visitor metrics
] as const;

export type ZoneType = (typeof ZONE_TYPES)[number];

export interface ZoneDraft {
  zone_id: string;
  name: string;
  type: ZoneType;
  /** Normalized 0..1 coords, resolution-independent — same format as edge config. */
  polygon: [number, number][];
}

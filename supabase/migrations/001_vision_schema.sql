-- ============================================================
-- SIMON Vision Layer — Phase 2 Schema
-- Three tables: raw events, per-visit sessions, hourly rollups.
-- Everything (dashboards, alerts, SIMON's answers) reads these.
-- ============================================================

-- ---------- Reference tables ----------

create table if not exists sites (
  site_id     uuid primary key default gen_random_uuid(),
  name        text not null,
  timezone    text not null default 'Africa/Lagos',
  created_at  timestamptz not null default now()
);

create table if not exists cameras (
  camera_id   uuid primary key default gen_random_uuid(),
  site_id     uuid not null references sites(site_id),
  label       text not null,              -- "entrance", "showroom-left"
  rtsp_url    text not null,
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);

create table if not exists zones (
  zone_id     uuid primary key default gen_random_uuid(),
  camera_id   uuid not null references cameras(camera_id),
  site_id     uuid not null references sites(site_id),
  name        text not null,              -- "e-bike-display", "counter", "queue"
  polygon     jsonb not null,             -- [[x,y],...] normalized 0..1 coords
  zone_type   text not null default 'display'
              check (zone_type in ('entrance','exit','display','counter','queue','restricted','loading')),
  created_at  timestamptz not null default now()
);

-- ---------- 1. Raw event stream (append-only) ----------

create table if not exists vision_events (
  event_id    uuid primary key default gen_random_uuid(),
  site_id     uuid not null references sites(site_id),
  camera_id   uuid not null references cameras(camera_id),
  zone_id     uuid references zones(zone_id),
  track_id    text not null,              -- anonymous per-visit visitor ID (edge-generated)
  event_type  text not null
              check (event_type in (
                'enter_site','exit_site',
                'enter_zone','exit_zone',
                'dwell_threshold',        -- metadata.threshold_s: 60 | 180 | 300
                'queue_join','queue_leave','queue_served',
                'interaction',            -- phase 3: pose-detected product touch
                'staff_engage',
                'anomaly'                 -- metadata.kind: after_hours | restricted_zone | loiter
              )),
  ts          timestamptz not null,
  metadata    jsonb not null default '{}'::jsonb,
  ingested_at timestamptz not null default now()
);

create index if not exists idx_ve_site_ts   on vision_events (site_id, ts);
create index if not exists idx_ve_track     on vision_events (track_id, ts);
create index if not exists idx_ve_type_ts   on vision_events (event_type, ts);

-- ---------- 2. Per-visit sessions (rolled up by background job) ----------

create table if not exists visitor_sessions (
  session_id          uuid primary key default gen_random_uuid(),
  site_id             uuid not null references sites(site_id),
  track_id            text not null,
  entry_time          timestamptz not null,
  exit_time           timestamptz,
  total_dwell_s       integer,
  group_size          integer default 1,
  zone_sequence       text[] not null default '{}',   -- ordered zone names
  zone_dwell          jsonb  not null default '{}',   -- {"e-bike-display": 240, ...}
  queued              boolean not null default false,
  queue_wait_s        integer,
  abandoned_queue     boolean not null default false,
  engaged_by_staff    boolean not null default false,
  time_to_engagement_s integer,
  converted           boolean,                        -- joined with POS by counter time-window
  pos_ref             text,                           -- optional POS transaction reference
  created_at          timestamptz not null default now(),
  unique (site_id, track_id, entry_time)
);

create index if not exists idx_vs_site_entry on visitor_sessions (site_id, entry_time);

-- ---------- 3. Hourly rollups (what SIMON queries) ----------

create table if not exists site_metrics_hourly (
  site_id             uuid not null references sites(site_id),
  hour                timestamptz not null,           -- truncated to hour, site TZ handled in job
  traffic_in          integer not null default 0,
  traffic_out         integer not null default 0,
  unique_visitors     integer not null default 0,
  avg_dwell_s         integer,
  zone_dwell          jsonb not null default '{}',    -- {"counter": {"visits": 41, "avg_dwell_s": 95}, ...}
  counter_reach_rate  numeric(5,4),                   -- sessions reaching counter / all sessions
  walkout_rate        numeric(5,4),                   -- no staff engagement & no counter
  queue_abandon_rate  numeric(5,4),
  staff_coverage_gaps integer not null default 0,     -- minutes with customers present, no staff
  anomalies           integer not null default 0,
  primary key (site_id, hour)
);

-- ---------- Edge box health ----------

create table if not exists edge_heartbeats (
  site_id      uuid not null references sites(site_id),
  camera_id    uuid references cameras(camera_id),
  ts           timestamptz not null default now(),
  fps          numeric(5,2),
  buffer_depth integer,                  -- unsynced events waiting in SQLite
  status       text not null default 'ok'
               check (status in ('ok','degraded','camera_down','sync_lag')),
  primary key (site_id, ts, status)
);

-- ---------- RLS placeholders (tighten before multi-tenant) ----------
alter table vision_events        enable row level security;
alter table visitor_sessions     enable row level security;
alter table site_metrics_hourly  enable row level security;
-- Policies to be defined per-tenant when networking/security phase begins.

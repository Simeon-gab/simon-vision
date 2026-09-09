-- 003: staff zone type + actor class on sessions.
--
-- Why: staff standing behind a counter were being rolled up as visitors
-- (seen on the SIMS counter camera, 2026-09-08). Zones typed 'staff' mark
-- staff-only floor; the rollup job classifies each session by zone
-- dominance (>= 50% of zone dwell inside staff zones => actor_class 'staff')
-- and keeps staff out of visitor metrics. No identity involved: it is
-- role-by-place, per-visit, per-day, exactly like every other track.
--
-- See docs/VISION_INTELLIGENCE.md section 4.

alter table zones drop constraint if exists zones_zone_type_check;
alter table zones add constraint zones_zone_type_check
  check (zone_type in ('entrance','exit','display','counter','queue',
                       'restricted','loading','staff'));

alter table visitor_sessions
  add column if not exists actor_class text not null default 'visitor'
    check (actor_class in ('visitor','staff'));

create index if not exists idx_vs_site_actor_entry
  on visitor_sessions (site_id, actor_class, entry_time);

-- Visitor metrics (traffic_in, unique_visitors, rates) now EXCLUDE staff.
-- Staff presence gets its own columns so coverage questions have data.
alter table site_metrics_hourly
  add column if not exists staff_sessions integer not null default 0,
  add column if not exists staff_dwell_s  integer not null default 0;

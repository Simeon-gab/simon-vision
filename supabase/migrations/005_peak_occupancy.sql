-- 005: peak occupancy per hour.
--
-- Max number of visitors on site at the same moment within the hour,
-- computed by the rollup job from visitor_sessions entry/exit overlap
-- (staff excluded). Feeds the dashboard occupancy view and, later, SIMON
-- questions like "when is the floor busiest?".

alter table site_metrics_hourly
  add column if not exists peak_occupancy integer not null default 0;

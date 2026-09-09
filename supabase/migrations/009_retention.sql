-- 009: retention for raw data.
--
-- vision_events is append-only and anonymous, but it is still the biggest
-- table and the rollups already hold everything the dashboard and SIMON
-- read (rule 4). Keep raw events long enough to re-run rollups after a
-- bug fix (90 days), heartbeats for a month, resolved alerts for a year.
-- Rollups (visitor_sessions, site_metrics_hourly) are never purged.

create or replace function purge_old_data(
  events_keep     interval default '90 days',
  heartbeats_keep interval default '30 days',
  alerts_keep     interval default '365 days'
) returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  n_events integer; n_beats integer; n_alerts integer;
begin
  delete from vision_events where ts < now() - events_keep;
  get diagnostics n_events = row_count;
  delete from edge_heartbeats where ts < now() - heartbeats_keep;
  get diagnostics n_beats = row_count;
  delete from alerts where resolved_at is not null and resolved_at < now() - alerts_keep;
  get diagnostics n_alerts = row_count;
  return jsonb_build_object('events', n_events, 'heartbeats', n_beats, 'alerts', n_alerts);
end;
$$;

-- Daily at 03:10 UTC (quiet everywhere the product is likely to run).
select cron.schedule('simon-purge', '10 3 * * *', $$select purge_old_data()$$);

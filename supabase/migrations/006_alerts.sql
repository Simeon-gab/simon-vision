-- 006: alerts, detected inside Supabase by pg_cron.
--
-- A dead edge box cannot report itself, so silent-camera detection must run
-- OFF the box. It runs here, every minute, with no third-party service and
-- no secret leaving Supabase. The dashboard reads open alerts; delivery
-- channels (email/push) attach later and read the same table.
--
-- Kinds:
--   camera_silent    no heartbeat for > 3 min (or never)      auto-resolves
--   camera_down      edge reports RTSP stalled                auto-resolves
--   sync_lag         edge reports a large unsynced backlog    auto-resolves
--   after_hours      anomaly event from the edge              until acknowledged
--   restricted_zone  anomaly event from the edge              until acknowledged

create extension if not exists pg_cron;
grant usage on schema cron to postgres;

create table if not exists alerts (
  alert_id        uuid primary key default gen_random_uuid(),
  site_id         uuid not null references sites(site_id),
  camera_id       uuid references cameras(camera_id),
  kind            text not null
                  check (kind in ('camera_silent','camera_down','sync_lag',
                                  'after_hours','restricted_zone')),
  severity        text not null default 'alert'
                  check (severity in ('alert','critical')),
  opened_at       timestamptz not null default now(),
  last_seen_at    timestamptz not null default now(),
  resolved_at     timestamptz,
  acknowledged_at timestamptz,
  source_event_id uuid unique,               -- anomaly alerts: the vision_event
  details         jsonb not null default '{}'::jsonb
);

-- One OPEN incident per camera per kind.
create unique index if not exists alerts_open_camera_kind
  on alerts (site_id, camera_id, kind) where resolved_at is null and camera_id is not null;
create index if not exists idx_alerts_site_open on alerts (site_id, opened_at desc) where resolved_at is null;

alter table alerts enable row level security;   -- service-key-only, like every table

create or replace function check_edge_health(stale_after interval default '3 minutes')
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
  r record;
  opened integer := 0;
begin
  for r in
    select c.site_id, c.camera_id, c.label, h.ts, h.status, h.buffer_depth
    from cameras c
    left join lateral (
      select ts, status, buffer_depth
      from edge_heartbeats
      where camera_id = c.camera_id
      order by ts desc
      limit 1
    ) h on true
    where c.active
  loop
    -- camera_silent: stale or never reported
    if r.ts is null or r.ts < now() - stale_after then
      insert into alerts (site_id, camera_id, kind, severity, details)
      values (r.site_id, r.camera_id, 'camera_silent', 'critical',
              jsonb_build_object('label', r.label, 'last_heartbeat', r.ts))
      on conflict (site_id, camera_id, kind) where resolved_at is null and camera_id is not null
      do update set last_seen_at = now();
      if found then opened := opened + 1; end if;
    else
      update alerts set resolved_at = now()
      where camera_id = r.camera_id and kind = 'camera_silent' and resolved_at is null;
    end if;

    -- camera_down / sync_lag: only meaningful on a FRESH heartbeat
    if r.ts is not null and r.ts >= now() - stale_after then
      if r.status = 'camera_down' then
        insert into alerts (site_id, camera_id, kind, severity, details)
        values (r.site_id, r.camera_id, 'camera_down', 'critical',
                jsonb_build_object('label', r.label))
        on conflict (site_id, camera_id, kind) where resolved_at is null and camera_id is not null
        do update set last_seen_at = now();
      else
        update alerts set resolved_at = now()
        where camera_id = r.camera_id and kind = 'camera_down' and resolved_at is null;
      end if;

      if r.status = 'sync_lag' then
        insert into alerts (site_id, camera_id, kind, severity, details)
        values (r.site_id, r.camera_id, 'sync_lag', 'alert',
                jsonb_build_object('label', r.label, 'buffer_depth', r.buffer_depth))
        on conflict (site_id, camera_id, kind) where resolved_at is null and camera_id is not null
        do update set last_seen_at = now(), details = excluded.details;
      else
        update alerts set resolved_at = now()
        where camera_id = r.camera_id and kind = 'sync_lag' and resolved_at is null;
      end if;
    end if;
  end loop;

  -- Anomaly events from the edge become alerts once (keyed by event id).
  insert into alerts (site_id, camera_id, kind, severity, opened_at, source_event_id, details)
  select e.site_id, e.camera_id,
         case when e.metadata->>'kind' = 'restricted_zone' then 'restricted_zone' else 'after_hours' end,
         'alert', e.ts, e.event_id,
         jsonb_build_object('zone_id', e.zone_id, 'track_id', e.track_id)
  from vision_events e
  where e.event_type = 'anomaly'
    and e.ingested_at > now() - interval '1 day'
    and not exists (select 1 from alerts a where a.source_event_id = e.event_id)
  on conflict (source_event_id) do nothing;

  return opened;
end;
$$;

-- Every minute. cron.schedule with an existing name updates that job.
select cron.schedule('simon-edge-health', '* * * * *', $$select check_edge_health()$$);

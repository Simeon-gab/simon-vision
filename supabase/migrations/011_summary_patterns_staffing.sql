-- 011: simon_site_summary gains `patterns` and `staffing`.
--
-- patterns: average visitors per weekday and per hour-of-day across the
--           window (site-local), with the busiest of each. "When should I
--           staff up?" needs these, not raw hours.
-- staffing: hours that had visitors but no staff session, when a staff
--           zone is configured. staff_zone_configured=false means the
--           gap numbers are meaningless and SIMON must say so.
-- Everything else in the response is unchanged (SIMON's zod schema treats
-- both as optional, so old and new can coexist).

create or replace function simon_site_summary(p_site_id uuid, p_days integer default 7)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  v_site      record;
  v_from      timestamptz;
  v_hb        timestamptz;
  v_last_hour timestamptz;
  v_totals    jsonb;
  v_days      jsonb;
  v_zones     jsonb;
  v_alerts    jsonb;
  v_busiest   jsonb;
  v_patterns  jsonb;
  v_staffing  jsonb;
  v_days_with_data integer;
  v_crit      integer;
  v_staff_zone boolean;
  caveats     text[] := '{}';
begin
  if p_days is null or p_days < 1 or p_days > 92 then
    return jsonb_build_object('error', 'p_days must be 1..92');
  end if;
  select site_id, name, timezone into v_site from sites where site_id = p_site_id;
  if not found then
    return jsonb_build_object('error', 'unknown site');
  end if;

  v_from := (date_trunc('day', now() at time zone v_site.timezone)
             - make_interval(days => p_days - 1)) at time zone v_site.timezone;

  select max(ts) into v_hb from edge_heartbeats where site_id = p_site_id;
  select max(hour) into v_last_hour from site_metrics_hourly where site_id = p_site_id;
  select exists (select 1 from zones where site_id = p_site_id and zone_type = 'staff' and active)
    into v_staff_zone;

  select jsonb_build_object(
    'visitors',            coalesce(sum(traffic_in), 0),
    'staff_sessions',      coalesce(sum(staff_sessions), 0),
    'peak_occupancy',      coalesce(max(peak_occupancy), 0),
    'avg_dwell_s',         case when sum(traffic_in) > 0
                             then round(sum(avg_dwell_s * traffic_in)::numeric / sum(traffic_in)) end,
    'counter_reach_rate',  case when sum(traffic_in) > 0
                             then round(sum(counter_reach_rate * traffic_in) / sum(traffic_in), 3) end,
    'walkout_rate',        case when sum(traffic_in) > 0
                             then round(sum(walkout_rate * traffic_in) / sum(traffic_in), 3) end,
    'anomalies',           coalesce(sum(anomalies), 0),
    'hours_with_traffic',  count(*) filter (where traffic_in > 0)
  ) into v_totals
  from site_metrics_hourly where site_id = p_site_id and hour >= v_from;

  select coalesce(jsonb_agg(jsonb_build_object(
           'date', d, 'visitors', v, 'peak_occupancy', p, 'staff_sessions', s) order by d), '[]'::jsonb),
         count(*) filter (where v > 0)
    into v_days, v_days_with_data
  from (
    select (hour at time zone v_site.timezone)::date as d,
           sum(traffic_in) as v, max(peak_occupancy) as p, sum(staff_sessions) as s
    from site_metrics_hourly
    where site_id = p_site_id and hour >= v_from
    group by 1
  ) x;

  select jsonb_build_object(
           'hour_local', to_char(hour at time zone v_site.timezone, 'YYYY-MM-DD HH24:00'),
           'visitors', traffic_in, 'peak_occupancy', peak_occupancy)
    into v_busiest
  from site_metrics_hourly
  where site_id = p_site_id and hour >= v_from and traffic_in > 0
  order by traffic_in desc, hour desc
  limit 1;

  select coalesce(jsonb_agg(jsonb_build_object(
           'zone', zone, 'visits', visits, 'total_dwell_s', total_s) order by total_s desc), '[]'::jsonb)
    into v_zones
  from (
    select z.key as zone,
           round(sum((z.value->>'visits')::numeric)) as visits,
           round(sum((z.value->>'visits')::numeric * (z.value->>'avg_dwell_s')::numeric)) as total_s
    from site_metrics_hourly h, jsonb_each(h.zone_dwell) z
    where h.site_id = p_site_id and h.hour >= v_from
    group by z.key
  ) q;

  select coalesce(jsonb_agg(jsonb_build_object(
           'kind', a.kind, 'severity', a.severity,
           'camera', (select label from cameras c where c.camera_id = a.camera_id),
           'opened_at', a.opened_at, 'acknowledged', a.acknowledged_at is not null)
           order by a.opened_at desc), '[]'::jsonb),
         count(*) filter (where a.severity = 'critical')
    into v_alerts, v_crit
  from alerts a where a.site_id = p_site_id and a.resolved_at is null;

  -- patterns: averages per weekday and per hour-of-day over the window.
  with days as (
    select d::date as d
    from generate_series((v_from at time zone v_site.timezone)::date,
                         (now() at time zone v_site.timezone)::date, interval '1 day') d
  ),
  wd_count as (
    select extract(isodow from d)::int as wd, count(*) as n from days group by 1
  ),
  wd_traffic as (
    select extract(isodow from (hour at time zone v_site.timezone))::int as wd, sum(traffic_in) as v
    from site_metrics_hourly where site_id = p_site_id and hour >= v_from group by 1
  ),
  by_wd as (
    select c.wd, c.n, coalesce(t.v, 0) as v,
           round(coalesce(t.v, 0)::numeric / c.n, 1) as avg_v
    from wd_count c left join wd_traffic t on t.wd = c.wd
  ),
  by_hr as (
    select extract(hour from (hour at time zone v_site.timezone))::int as hr,
           sum(traffic_in) as v,
           round(sum(traffic_in)::numeric / (select count(*) from days), 1) as avg_v
    from site_metrics_hourly where site_id = p_site_id and hour >= v_from
    group by 1
  )
  select jsonb_build_object(
    'by_weekday', (select jsonb_agg(jsonb_build_object(
                     'weekday', to_char(date '2024-01-01' + (wd - 1), 'Dy'),
                     'avg_visitors_per_day', avg_v, 'days_in_window', n) order by wd) from by_wd),
    'busiest_weekday', (select to_char(date '2024-01-01' + (wd - 1), 'Dy') from by_wd
                        where v > 0 order by avg_v desc, wd limit 1),
    'by_hour', (select coalesce(jsonb_agg(jsonb_build_object(
                  'hour', hr, 'avg_visitors_per_day', avg_v) order by hr), '[]'::jsonb) from by_hr),
    'busiest_hour_of_day', (select hr from by_hr where v > 0 order by avg_v desc, hr limit 1)
  ) into v_patterns;

  -- staffing: customer hours with nobody classified as staff on the floor.
  select jsonb_build_object(
    'staff_zone_configured', v_staff_zone,
    'hours_with_traffic',    count(*) filter (where traffic_in > 0),
    'hours_without_staff',   case when v_staff_zone
                               then count(*) filter (where traffic_in > 0 and staff_sessions = 0) end,
    'coverage_gap_rate',     case when v_staff_zone and count(*) filter (where traffic_in > 0) > 0
                               then round((count(*) filter (where traffic_in > 0 and staff_sessions = 0))::numeric
                                          / count(*) filter (where traffic_in > 0), 3) end
  ) into v_staffing
  from site_metrics_hourly where site_id = p_site_id and hour >= v_from;

  if v_hb is null then
    caveats := array_append(caveats, 'No edge heartbeat has ever been received for this site; counts may be incomplete.');
  elsif v_hb < now() - interval '3 minutes' then
    caveats := array_append(caveats, format('Edge box silent since %s; recent hours may be missing.',
                                 to_char(v_hb at time zone v_site.timezone, 'YYYY-MM-DD HH24:MI')));
  end if;
  if v_last_hour is null then
    caveats := array_append(caveats, 'No rollups exist yet for this site.');
  elsif v_last_hour < now() - interval '2 hours' then
    caveats := array_append(caveats, format('Last rolled-up hour is %s; anything newer is not yet in the metrics.',
                                 to_char(v_last_hour at time zone v_site.timezone, 'YYYY-MM-DD HH24:00')));
  end if;
  if coalesce(v_days_with_data, 0) < p_days then
    caveats := array_append(caveats, format('Only %s of the %s requested days have any traffic data.',
                                 coalesce(v_days_with_data, 0), p_days));
  end if;
  if coalesce(v_crit, 0) > 0 then
    caveats := array_append(caveats, format('%s open critical alert(s).', v_crit));
  end if;
  if not v_staff_zone then
    caveats := array_append(caveats, 'No staff zone is configured, so staff presence and coverage gaps are unknown.');
  end if;

  return jsonb_build_object(
    'site',       jsonb_build_object('site_id', v_site.site_id, 'name', v_site.name,
                                     'timezone', v_site.timezone),
    'window',     jsonb_build_object('days', p_days, 'from', v_from, 'to', now(),
                                     'timezone', v_site.timezone),
    'source',     'site_metrics_hourly + alerts + edge_heartbeats (rollups only; no raw events, no video)',
    'freshness',  jsonb_build_object('generated_at', now(), 'last_heartbeat', v_hb,
                                     'last_rollup_hour', v_last_hour),
    'totals',        v_totals,
    'busiest_hour',  v_busiest,
    'by_day',        v_days,
    'zone_attention', v_zones,
    'patterns',      v_patterns,
    'staffing',      v_staffing,
    'open_alerts',   v_alerts,
    'caveats',       to_jsonb(caveats)
  );
end;
$$;

-- 007: alert delivery from inside Supabase (pg_net + Vault).
--
-- Every minute, after check_edge_health(), deliver_alerts() POSTs each new
-- open alert to a webhook whose URL lives in Supabase Vault. No provider
-- key is ever in the repo, the dashboard, or an edge box. Until the secret
-- exists the function is a no-op, so this is safe to apply now.
--
-- Setup (SQL editor, once):
--   Telegram bot (simplest, free):
--     select vault.create_secret('https://api.telegram.org/bot<TOKEN>/sendMessage', 'alert_webhook_url');
--     select vault.create_secret('<chat_id>', 'alert_telegram_chat_id');
--   Any generic JSON webhook (Slack incoming webhook, n8n, Make, ...):
--     select vault.create_secret('https://hooks.example/...', 'alert_webhook_url');
--   Body is {"text": "..."} plus an "alert" object, or Telegram's
--   {"chat_id","text"} when alert_telegram_chat_id is set.

create extension if not exists pg_net;

alter table alerts add column if not exists delivered_at timestamptz;
create index if not exists idx_alerts_undelivered on alerts (opened_at)
  where delivered_at is null and resolved_at is null;

create or replace function alert_title(kind text) returns text
language sql immutable as $$
  select case kind
    when 'camera_silent'   then 'Edge silent (no heartbeat)'
    when 'camera_down'     then 'Camera down (stream stalled)'
    when 'sync_lag'        then 'Sync lag (events piling up on the box)'
    when 'after_hours'     then 'After-hours presence'
    when 'restricted_zone' then 'Restricted zone entry'
    else kind end
$$;

create or replace function deliver_alerts()
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
  url  text;
  chat text;
  r    record;
  msg  text;
  body jsonb;
  n    integer := 0;
begin
  select decrypted_secret into url  from vault.decrypted_secrets where name = 'alert_webhook_url'       limit 1;
  if url is null then return 0; end if;
  select decrypted_secret into chat from vault.decrypted_secrets where name = 'alert_telegram_chat_id' limit 1;

  for r in
    select a.alert_id, a.kind, a.severity, a.opened_at, a.details,
           s.name as site, s.timezone as tz, c.label as camera
    from alerts a
    join sites s on s.site_id = a.site_id
    left join cameras c on c.camera_id = a.camera_id
    where a.delivered_at is null and a.resolved_at is null
    order by a.opened_at
    limit 20
  loop
    msg := format('[SIMON Vision] %s: %s%s, since %s',
                  r.site,
                  alert_title(r.kind),
                  coalesce(' - ' || r.camera, ''),
                  to_char(r.opened_at at time zone r.tz, 'HH24:MI DD Mon'));
    if chat is not null then
      body := jsonb_build_object('chat_id', chat, 'text', msg);
    else
      body := jsonb_build_object(
        'text', msg,
        'alert', jsonb_build_object('kind', r.kind, 'severity', r.severity,
                                    'site', r.site, 'camera', r.camera,
                                    'opened_at', r.opened_at, 'details', r.details));
    end if;
    perform net.http_post(url := url, body := body,
                          headers := '{"Content-Type": "application/json"}'::jsonb);
    update alerts set delivered_at = now() where alert_id = r.alert_id;
    n := n + 1;
  end loop;
  return n;
end;
$$;

-- Same minute job: detect, then deliver.
select cron.schedule('simon-edge-health', '* * * * *',
                     $$select check_edge_health(); select deliver_alerts();$$);

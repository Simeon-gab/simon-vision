-- 010: alert webhook payload carries ids so SIMON can route and dedupe.
--
-- SIMON (the brain) receives Vision alerts at /api/webhooks/vision and maps
-- site_id -> store; alert_id makes retries idempotent. Vault setup:
--   select vault.create_secret('https://<simon-app>/api/webhooks/vision?token=<VISION_WEBHOOK_SECRET>', 'alert_webhook_url');
-- (no alert_telegram_chat_id: Telegram is not used; SIMON is the channel.)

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
    select a.alert_id, a.site_id, a.kind, a.severity, a.opened_at, a.details,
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
        'alert', jsonb_build_object(
          'alert_id', r.alert_id, 'site_id', r.site_id,
          'kind', r.kind, 'severity', r.severity,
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

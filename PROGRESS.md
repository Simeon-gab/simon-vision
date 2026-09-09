# Progress Log

## 2026-08-05
- Phase 1 complete: schema (7 tables), simulator (161 visitors / 1,706 events),
  rollup pipeline validated end-to-end. Metrics computable from events alone.
- Phase 2 Step 1 validated on real footage (Intel people-detection.mp4):
  9 unique people tracked, 33 events, 3 zone crossings, 50s video in 26s on CPU.
- Fixed: tracks lost mid-zone now emit exit_zone before exit_site (zones.py).
- Repo restructured to full project layout; matplotlib dependency dropped
  from zone engine (pure stdlib ray-casting).

## 2026-08-12
- Phase 2 Step 2 (live RTSP) implemented in edge/pipeline/:
  - rtsp.py: threaded latest-frame reader — no RTSP buffer lag behind a slow
    model; reconnects forever with exponential backoff (1s..60s cap); exposes
    receive fps / reconnect count / frame age for monitoring.
  - main.py rewritten: heartbeats now report honest status
    (ok/degraded/camera_down/sync_lag from stream health + buffer depth),
    graceful SIGINT/SIGTERM shutdown closes open tracks so sessions complete,
    optional Supabase sync thread starts when a service key is configured.
  - `--video` mode runs recorded footage through the SAME production path
    (ZoneEngine -> EventEmitter -> LocalBuffer) — this is how SIMS footage
    will be validated.
- Smoke-validated on sample footage via the production path: 8 tracks,
  38 events, every enter_zone/enter_site paired with an exit. 6 eff-fps.
- Env note: this machine's Python 3.14 now has the full edge stack; GitHub's
  release CDN is unreachable here — yolo11n.pt fetched from the Hugging Face
  mirror (huggingface.co/Ultralytics/YOLO11) instead.
- Tests: 11 passing (zones, rollup, + new rtsp backoff/health/frame-handoff).
- After-hours anomaly alerts (the remaining unblocked Phase 2 item):
  - anomaly.py: AnomalyMonitor sits between ZoneEngine and EventEmitter;
    emits 'anomaly' (kind: after_hours) on enter_site outside business
    hours, and (kind: restricted_zone) on entry to zones typed 'restricted'.
    Business hours + timezone are per-site config (config.yaml `site:`),
    zoneinfo-based, overnight spans supported. Pure stdlib.
  - rollup.py: anomalies now counted into hourly metrics
    (site_metrics_hourly.anomalies), incl. hours with no sessions.
  - buffer.py: outbox rows get created_at; sync loop trims synced rows
    older than 7 days hourly (unsynced rows are never deleted).
- Tests: 22 passing. Smoke re-run through the anomaly wiring: identical
  clean event stream (config.test.yaml deliberately has no business_hours —
  clip timestamps start at epoch 0).

## 2026-08-12 (later)
- Phase 3 STARTED — dashboard scaffolded (Next.js 16.3, TS, Tailwind v4)
  and first two pages working, verified in-browser:
  - `/` Overview: KPI tiles (visitors, avg dwell, counter reach, walkouts,
    anomalies), visitors-per-hour column chart with hover tooltips + table
    view, zone-attention bars, camera health chips (status enum matches
    edge_heartbeats). Light+dark via validated dataviz reference palette.
  - `/zones` Zone editor: draw polygons over a camera reference frame
    (or blank canvas), drag vertices, name/type per schema enum, exports
    YAML in the exact edge/config.yaml format (normalized 0..1 coords).
    Config push to edge boxes comes with Supabase sync.
  - Data layer reads ROLLUPS ONLY. Deterministic demo dataset until
    Supabase env vars are set (see dashboard/README.md); Supabase provider
    already written (site_metrics_hourly + edge_heartbeats).
  - `npm run build` green; both pages exercised via browser automation.
- Date-range filter + Trends view added (same session):
  - Data layer now serves 30 days of daily rollups alongside today's hourly
    (mock generates a weekly-shaped month, Sundays closed; Supabase provider
    aggregates site_metrics_hourly -> daily server-side).
  - Overview: Today / 7 days / 30 days segmented filter (?range= param);
    KPIs, chart granularity (hourly vs daily) and zone attention follow it.
  - `/trends`: visitors/day line, counter-reach vs walkout (2-series with
    legend), avg dwell — crosshair + shared tooltip, closed days gap the
    rate lines instead of plunging to zero, table views included.
  - New reusable ColumnChart + LineChart (pixel-true SVG via ResizeObserver).
  - Verified in-browser: range switching, hover/crosshair, label overflow.

## 2026-08-13
- Supabase LIVE: reused the account's empty project (ohbwlkdwyqxtfqumqjxz,
  eu-central-1). Applied 001_vision_schema + new 002_enable_rls (RLS now on
  ALL tables, no anon policies — service-key-only posture; security advisors
  show zero errors). Seeded SIMS Showroom site + entrance camera:
  - site_id  df49ff15-9c26-4e48-99fd-d6daf2e25e43
  - camera_id 1861f79a-7553-4ab3-b747-4086acec0cd6
  - url https://ohbwlkdwyqxtfqumqjxz.supabase.co
- Wired into edge/config.yaml, .env.example, dashboard/.env.local
  (service key left blank — user pastes it; then dashboard goes live and
  edge sync activates via SUPABASE_SERVICE_KEY env var).

- E2E chain staged: test zones seeded in Supabase (left/right on entrance
  cam), --video runs now anchor timestamps to wall clock, sync_once.py
  (one-shot outbox drain) + rollup_supabase.py (production rollup job:
  events -> sessions -> hourly, idempotent upserts) written. 38 sample
  events wait in e2e_outbox.db. Blocked ONLY on the service_role key.
- Git hygiene fixed: author email was a placeholder (contributions never
  counted) and the only commit was empty. Real email set; project committed
  as per-phase commits.

- E2E VALIDATED LIVE (2026-08-13): sample footage -> 38 events with real
  IDs -> sync_once -> Supabase -> rollup_supabase -> 8 visitor_sessions +
  1 site_metrics_hourly row, verified by SQL. Every layer of the
  architecture has now run against production infrastructure.

- Rollup scheduled: Windows Task Scheduler task "SIMON-Vision-Rollup"
  runs scripts/run_rollup.cmd every 15 min (battery-safe settings,
  StartWhenAvailable, 10-min kill limit), logging to logs/rollup.log.
  Runs while the user is logged in — same lifetime as the dev edge box.
  Phase 4 moves this to a cloud job (pg_cron/Inngest).

## 2026-09-08
- FIRST REAL CCTV FOOTAGE through the production path (main.py --video,
  config.test.yaml): three 7 s DVR exports from the SIMS counter camera
  (data/samples/a|b|c.MP4, 640x360 @ 15 fps, burned-in timestamp 20/08/2026).
  - a.MP4: 4 people visible -> 3 stable tracks + 1 flickering track on the
    staff member half-hidden behind the back counter/glass (ids 4/5/6 are the
    same occluded person re-acquired; not a pipeline bug). 31 events.
  - b.MP4: 2 people -> exactly 2 tracks, 10 events.
  - c.MP4: empty scene, staff member walks in at ~1.3 s -> 1 track, 5 events.
  - Detection confidence 0.75-0.92 on fully visible people; ~7.5 effective fps
    on CPU, roughly real time. All end-of-clip exits close via
    closed_on_track_loss as designed.
  - Verified visually with annotated contact sheets (ids + boxes per frame).
- Observations for the SIMS deployment:
  - This is a counter/kitchen camera, not the showroom floor. Left/right test
    zones are meaningless here; real zones = "counter" (customer side) and a
    "staff" area behind the counter that should be excluded from visitor
    counts (needs a staff-zone type or a per-zone `counts_as_visitor` flag).
  - 7 s clips are too short for the 5/10/20 s dwell thresholds; need longer
    exports (>= 2 min) or the RTSP stream for dwell/session validation.
  - Camera resolution is 640x360 (sub-stream). Fine for yolo11n; ask for the
    recorder model to get the RTSP main/sub-stream URL.

- docs/VISION_INTELLIGENCE.md written (2026-09-09): SIMON-specific rewrite of
  the GPT-6 Astra guide. Defines actor classes (customer/staff/vehicle/goods/
  livestock), the new read-only Business Context layer (POS, inventory, rota,
  deliveries, expense logs) SIMON joins rollups against, an insight catalogue
  per vertical (retail, warehouse, manufacturing, farm), the grounding
  contract, validation metrics that replace mAP, action tiers, and roadmap
  deltas (staff zone type + actor_class now; zone metadata in P3; connectors
  in P5; Phase 7 site templates).

- Staff zone type + actor_class BUILT (2026-09-09):
  - Edge: zones typed `staff` pass through unchanged (edge stays dumb).
  - Rollup (scripts/rollup.py): `ZONE_TYPES` map + `classify_actor()`;
    a session with >= 50% of its zone dwell in staff zones is `staff`.
    Staff are excluded from traffic_in/rates; new hourly `staff_sessions`,
    `staff_dwell_s`. rollup_supabase.py reads zone_type from the zones table
    and upserts the new columns, falling back (with a WARNING) if 003 is
    not applied yet so the 15-min job never breaks.
  - Schema: supabase/migrations/003_staff_zone_actor_class.sql (zone_type
    'staff', visitor_sessions.actor_class, hourly staff columns).
    APPLIED LIVE 2026-09-09 via the Supabase connector once the user
    re-connected it to the owning account (project renamed "Simon-Vision").
    Live zones seeded for the entrance camera: staff-area
    (488cabd7-13f4-4793-ad3c-7c116dd097c2, type staff) and counter
    (4ad2d923-d9de-4551-babb-267ad3e24f5a). edge/config.sims.yaml now
    carries the live IDs.
  - LIVE E2E with the split: a.MP4 -> 31 events -> sync_once -> Supabase ->
    rollup_supabase (no fallback warnings) -> visitor_sessions rows show
    actor_class visitor x3 / staff x3; site_metrics_hourly 11:00 row shows
    traffic_in=3, staff_sessions=3, staff_dwell_s=7, counter_reach=100%.
  - Dashboard: "staff" in ZONE_TYPES; HourlyMetric gains optional
    staff_sessions/staff_dwell_s. tsc clean.
  - Dev tool: scripts/rollup_outbox.py <outbox.db> <config.yaml> rolls up a
    --video outbox with real zone names/types and prints actor classes.
  - edge/config.sims.yaml: SIMS counter camera, `staff-area` behind the
    counter + `counter` in front, boundary just under the counter top.
  - Validated on the three SIMS clips: a.MP4 -> 3 visitors (in front) +
    the occluded person behind the counter as staff (ids 4/5/6);
    b.MP4 -> 1 visitor + the hat-wearing man classified staff at 70%
    (he walks behind the counter to the sink); c.MP4 -> hairnet staff 88%.
    Hourly: visitors=3/1/0, staff_sessions=3/1/1. No staff counted as traffic.
  - Tests: 24 passing (2 new in tests/test_rollup.py).

- Dashboard checked LIVE against Supabase (2026-09-09, `npm run dev`,
  http://localhost:3000): overview shows Visitors 3 / Staff sessions 3 /
  counter reach 100% for the 11:00 hour. No Vercel needed to check results;
  Vercel is only for public hosting (Phase 4).
  - New "Staff sessions" KPI tile (overview), staff_sessions carried into
    daily aggregates.
  - BUG FIXED in dashboard/src/lib/data/supabase.ts: the "today" key was
    built with toISOString() after setting *local* midnight, so for any site
    east of UTC (Lagos is +1) it named yesterday and filtered today's rows
    out — every tile read zero. Now uses a local-date key for both the
    today filter and daily grouping.
  - Known non-issue: Next dev overlay reports a hydration mismatch on
    <html style="--accent..."> — those vars are not in our layout; a browser
    extension injects them. Ignore.

- ZONE CONFIG PUSH built (2026-09-09) — rule 5 closed end to end:
  - Dashboard zone editor is LIVE when Supabase env is set: camera picker,
    loads the camera's active zones, "Save to Supabase" upserts them
    (server action, validated: uuid, 0..1 coords, >=3 points, unique
    names). Removing a zone hard-deletes it if unused; if vision_events
    reference it, it is RETIRED (active=false, migration 004) so history
    keeps its name and the edge stops loading it. YAML export stays as the
    fallback for boxes without a key.
  - Edge (edge/pipeline/config_sync.py): zones resolve Supabase -> local
    cache (<outbox>.zones.json) -> config.yaml. main.py pulls at startup
    and every 5 min; a changed remote config hot-swaps via
    ZoneEngine.replace_zones() (closes open zone visits with dwell, keeps
    track state so no duplicate sessions, re-enters under new geometry).
    `--local-zones` forces the yaml block. main.py now also reads the repo
    .env (no override) so dev runs have the service key.
  - Verified: editor lists the 4 live entrance-camera zones and saves;
    `main.py --video c.MP4` logs "4 zones from supabase" and writes the
    cache. Tests: 32 passing (8 new in tests/test_config_sync.py incl.
    hot-swap semantics).
  - Note: --video runs now take ~45 s wall for a 7 s clip while the Next
    dev server is running on the same laptop (was ~9 s idle). CPU
    contention, not the fetch; fine for validation.

- OCCUPANCY VIEW built (2026-09-09): /occupancy page.
  - Rollup: `peak_occupancy` per hour (migration 005, applied live) = max
    concurrent visitors from session entry/exit overlap, staff excluded;
    scripts/rollup.py peak_occupancy_by_hour(), tested.
  - Data layer: `weekPattern` (weekday x hour avg visitors + max peak over
    the 30-day window; missing slots count as 0) in both providers.
  - UI: tiles (peak today, busiest hour, avg per open hour, busiest
    weekday), peak-occupancy column chart, weekday x hour Heatmap
    (sequential one-hue ramp mixed toward the surface, per-cell tooltip
    with peak, direct label on max, table view). Nav link added.
  - Verified live via curl (browser extension unresponsive): peak 3,
    busiest hour 11:00, busiest weekday Thu. Tests: 33 passing, tsc clean.

- PHASE 4 KICKOFF (2026-09-09), the parts that need no hardware:
  - Stale heartbeats: dashboard camera chips are now one per configured
    camera (cameras table), joined to the latest heartbeat. Older than 3 min
    => "Edge silent" (critical) whatever the edge last reported; never
    reported => "No heartbeat". Age shown when >= 90 s. Before this a dead
    box kept showing "Online" forever.
  - Multi-camera: config.yaml takes a `cameras:` list (legacy `camera:`
    still works). main.py --camera <id> selects one; with several cameras
    each gets its own outbox (<stem>-<id8>.db). edge/run_site.py supervises
    one process per camera with exponential restart backoff (2..60 s, reset
    after 2 min healthy) and forwards SIGINT/SIGTERM for clean exits.
  - Auth gate: DASHBOARD_PASSWORD env enables src/proxy.ts (Next 16 proxy):
    every page redirects to /login until the session cookie (SHA-256 of the
    password, httpOnly, 30 d) is set; /logout clears it. Unset = open (dev).
    Verified with curl on a gated instance: 307 -> /login without/with bad
    cookie, 200 with the right cookie, /logout clears.
  - Tests: 39 passing (6 new in tests/test_multicam.py). tsc clean.

- PHASE 4, deploy + cloud rollup (2026-09-09):
  - Rollup off the laptop: runs ON THE EDGE BOX via systemd timer
    (edge/deploy/simon-vision-rollup.{service,timer}, every 15 min,
    Persistent). Same validated Python, no SQL rewrite, and the service
    key never leaves the site. A GitHub Actions variant was written first
    and REMOVED at the user's request (no secrets in third-party services).
    rollup_supabase.py rolls up every site when SITE_ID is unset; the env
    template pins SITE_ID per box. Dev laptop's Task Scheduler job stays
    as the dev-time equivalent.
  - Edge deploy packaging: edge/deploy/{install.sh, simon-vision.service,
    env.example, README.md}. install.sh -> /opt/simon-vision + venv,
    /etc/simon-vision/{config.yaml,env}, /var/lib/simon-vision outbox,
    hardened systemd unit running run_site.py with Restart=always.
  - edge/doctor.py preflight for the site visit: python, imports, weights,
    config placeholders, each RTSP stream (first frame <10 s), Supabase
    reachability, zones per camera. Exit 1 on FAIL. Verified: sims config
    10/10 pass; production template fails on its placeholder rtsp_url as
    intended.
  - Tests: 43 passing (4 new in tests/test_deploy.py).

- ALERTS built inside Supabase (2026-09-09), migration 006 applied live:
  - Why in Supabase: a dead edge box cannot report itself, and the user
    rules out third-party services. pg_cron (enabled) runs
    check_edge_health() every minute; no secret leaves the project.
  - `alerts` table: camera_silent (no heartbeat > 3 min or never; critical),
    camera_down, sync_lag (from fresh heartbeat status; auto-resolve when
    healthy), after_hours / restricted_zone (one alert per anomaly event,
    keyed by source_event_id; open until acknowledged). One open incident
    per camera per kind (partial unique index). RLS on, service-key only.
  - Dashboard: AlertsPanel on the overview lists open alerts with age and
    an Acknowledge action (anomaly alerts also resolve on ack; camera
    alerts resolve only when the health check sees the camera back).
  - Verified live: entrance camera (never reported) -> open camera_silent
    alert; cron job simon-edge-health active. Auto-resolve and anomaly
    paths verified in rolled-back transactions. tsc clean.
  - Delivery channel (email/Telegram/WhatsApp) still needs a provider
    decision; it will read this table (pg_net from Supabase, key in Vault).

- PHASE 4 FINISHED + phase review (2026-09-09):
  - Alert delivery inside Supabase (migration 007): pg_net enabled;
    deliver_alerts() POSTs new open alerts to a webhook URL stored in
    Supabase Vault (Telegram when alert_telegram_chat_id is also set,
    otherwise generic JSON). Dormant until the secret exists; verified in
    a rolled-back transaction that a request is queued. Cron job now runs
    check_edge_health() then deliver_alerts() every minute.
  - Structured logging on the edge (edge/pipeline/log.py): text or JSON
    lines (SIMON_LOG=json), per-camera context bound once; all prints in
    main.py, config_sync.py, buffer.py, run_site.py converted. Tested.
  - Phase 3 exit gap closed: /cameras page (add, edit label/URL with the
    password masked, activate/deactivate). tsc clean.
  - Phase 5 started: simon_site_summary(site_id, days) RPC (migration 008,
    service-role only) returns totals, by-day, busiest hour, zone
    attention, open alerts, freshness and caveats. Verified via the
    Python client: 11 visitors / 3 staff / peak 3 over 30 days with four
    caveats (no heartbeat ever, last rollup hour, 2 of 30 days, 1 critical
    alert). Two SQL bugs fixed on the way (int cast on 6.0 dwell values;
    text[] || literal parsed as array).
  - docs/PHASES.md rewritten with per-phase status, exit checks and the
    exact list of what only the site can unblock. Tests: 46 passing.

- More unblocked work (2026-09-09, later):
  - Retention (migration 009, applied): purge_old_data() deletes raw
    vision_events > 90 d, heartbeats > 30 d, resolved alerts > 365 d;
    rollups never purged. pg_cron job simon-purge daily 03:10 UTC.
  - Dashboard on the edge box: install.sh --with-dashboard builds the
    Next app on the box and installs simon-vision-dashboard.service
    (port 3000, LAN, password-gated; env in /etc/simon-vision/
    dashboard.env). Keeps the service key off any hosting provider.
  - scripts/spot_check.py: records manual hourly counts vs rollups into
    docs/validation/spot_checks.csv and reports the Phase 2 exit gate
    (>= 10 checks, median abs error <= 10%). Tested.
  - docs/SIMON_TOOL.md: the tool definition, response fields and grounding
    rules for the SIMON assistant; scripts/simon_summary.py renders the
    live summary the way a grounded answer must read (caveats first).

- SIMON IS THE BRAIN (2026-09-09): Vision wired into the existing SIMON
  assistant (repo ~/Desktop/simon) instead of any new assistant or Telegram.
  In the SIMON repo:
  - src/lib/vision/client.ts: per-store Vision connection (connections row
    provider 'simon_vision', or VISION_* env for the anchor store).
  - src/lib/ai/tools/vision.ts: analyst tool get_footfall_summary ->
    simon_site_summary RPC; zod-validated; wired into agents/analyst.ts
    with a prompt rule to voice caveats + freshness first. Morning
    briefing context gains footfall_last_7_days (null if not connected).
  - /api/webhooks/vision?token=...: receives Vision alerts (shared secret,
    constant-time), records an events row (idempotent on alert_id),
    pushes to devices, WhatsApp for critical. docs/VISION.md written.
  - Verified live: verify-vision.ts got the summary through SIMON's code
    path (3 visitors, caveats first). SIMON typecheck clean, 9 new tests.
  In this repo: migration 010 makes the alert webhook body carry
  alert_id + site_id. Vault URL to set once SIMON has a public URL:
  https://<simon-app>/api/webhooks/vision?token=<VISION_WEBHOOK_SECRET>
  (SIMON's NEXT_PUBLIC_APP_URL is still localhost, so delivery waits on
  a SIMON deployment; detection and the dashboard panel work now).

- Phase 5 continued (2026-09-09): conversion join + answer audit (SIMON repo).
  - get_footfall_summary now returns `conversion` = SIMON transactions /
    Vision visitors for the same window (computeConversion, deterministic,
    with a plain-English note; null if sales fail). Analyst prompt tells
    the model to quote it rather than divide.
  - src/scripts/verify-vision-analyst.ts: runs footfall questions through
    the real analyst and checks tool use, voiced caveats and cost.
  - SIMON tests: 11 vision tests, typecheck clean.

- simon_site_summary v3 (migration 011, applied): adds `patterns`
  (avg visitors per weekday and per hour-of-day, busiest of each) and
  `staffing` (customer hours with no staff session; coverage_gap_rate;
  null + caveat when no staff zone exists). SIMON schema/prompt/tests
  updated (optional fields, older projects still parse).
- Note: the SIMON repo commit for the integration was made LOCALLY by me
  (091049c) because the pasted cd with a Windows path failed in Git Bash
  twice and the commits landed in this repo instead. User only pushes.

- SIMON UI + briefing (2026-09-09, simon repo): /floor summoned surface
  (visitors, peak, share who bought, per-day chart, busiest hour/weekday,
  most attended zone, dwell, walkouts, coverage gaps, open alerts, caveats
  first) following SIMON's DESIGN.md; morning briefing prompt narrates
  footfall_last_7_days only when it adds something and voices caveats.

## Next
- [ ] Deploy SIMON somewhere reachable, then create the Vault secret
      alert_webhook_url in the Vision project pointing at it
- [x] left/right test zones retired (active=false) on the entrance camera;
      edge now loads "2 zones from supabase". Retire path verified at DB
      level; the editor's Remove+Save click-through is still to be eyeballed
      (browser extension stopped responding mid-session).
- [x] Migration 003 applied live; staff-area + counter zones seeded (2026-09-09)
- [x] Run pipeline on SIMS footage (3 counter-cam DVR clips, 2026-09-08)
- [ ] Get longer SIMS exports (>= 2 min, showroom-floor camera) for dwell/session checks
- [ ] Staff-area zone exclusion so staff behind the counter aren't counted as visitors
- [ ] Identify SIMS recorder brand/model -> RTSP URL format
- [ ] Point config.yaml at a real RTSP stream; continuous-run validation
      (reconnects, dropped-frame monitoring) -> week-long production data
- [x] Dashboard zone-editor push-to-Supabase (2026-09-09)
- [x] Dashboard occupancy view + weekday pattern (2026-09-09)

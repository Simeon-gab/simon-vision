# CLAUDE.md — SIMON Vision

## What this project is

Edge-first retail vision analytics: existing CCTV/IP cameras -> YOLO11 + ByteTrack
on an on-site edge box -> zone/event engine -> offline-first buffer -> Supabase ->
rollup metrics -> dashboard + SIMON (conversational business assistant) on top.

Reference deployment site: SIMS bike/e-bike showroom. Global product ambitions —
never hardcode country/market assumptions.

## Non-negotiable design rules

1. **Edge-first**: video NEVER leaves the site. Only structured JSON events sync.
2. **Offline-first**: every event lands in SQLite (edge/pipeline/buffer.py) before
   any network call. Power/ISP outages must lose nothing.
3. **Anonymous by default**: track_id is per-visit/per-day. No faces, no
   cross-visit identity until consent-based Phase 6 features.
4. **Dashboard & SIMON read rollups only** (visitor_sessions, site_metrics_hourly),
   never raw vision_events.
5. **Zones are config, not code**: polygons in normalized 0..1 coords, pushed
   from the dashboard (zones table -> edge pulls via config_sync.py: Supabase
   -> local cache -> config.yaml; hot-swapped every 5 min).
6. **No AI/LLM logic inside the counting pipeline.** SIMON consumes trusted data;
   it is never in the critical path.

## Repo map

- `edge/` — Python pipeline (detect -> track -> zones -> events -> buffer);
  config_sync.py pulls zone config from Supabase with cache/yaml fallback;
  run_site.py supervises one main.py process per camera (`cameras:` list);
  doctor.py is the site-visit preflight; deploy/ has install.sh + systemd unit
  - `run_video_test.py` — Phase 2 Step 1 runner for recorded video
- `supabase/migrations/` — schema: sites, cameras, zones, vision_events,
  visitor_sessions (actor_class), site_metrics_hourly, edge_heartbeats,
  alerts (+ check_edge_health() and deliver_alerts() on pg_cron every
  minute; webhook URL in Vault -> SIMON's /api/webhooks/vision),
  simon_site_summary() RPC for SIMON (the brain lives in ~/Desktop/simon)
- `scripts/` — simulate.py (synthetic showroom day), rollup.py (events ->
  sessions -> hourly metrics), rollup_supabase.py (the live job, all sites;
  scheduled on the edge box by edge/deploy/simon-vision-rollup.timer), rollup_outbox.py
  (dev: roll up a --video outbox with a config's zones)
- `tests/` — pytest; run with `python -m pytest tests/ -q`
- `dashboard/` — Phase 3 Next.js app (overview with alerts + camera health,
  occupancy + weekday heatmap, trends, zone editor, cameras admin, password
  gate; demo data until Supabase env is set; see dashboard/README.md)
- `docs/` — ARCHITECTURE.md, PHASES.md (status per phase), VISION_INTELLIGENCE.md
  (intelligence layer design), SIMON_TOOL.md (the assistant's tool contract),
  validation/spot_checks.csv (Phase 2 exit measurements)
- `data/samples/` — test footage

## Current status

- Phase 1 (Foundation): DONE — schema, simulator, rollup validated end-to-end.
- Phase 2 Step 1: VALIDATED on sample footage (9 people tracked, zone
  crossings correct, real-time on CPU).
- Phase 2 Step 2: CODE COMPLETE — rtsp.py (threaded reader, backoff
  reconnects) + main.py (health heartbeats, graceful shutdown, sync thread,
  `--video` mode through the production path). Smoke-validated on sample
  footage. Awaiting: SIMS footage run, then a real RTSP stream.
- After-hours + restricted-zone anomaly alerts: DONE (edge/pipeline/anomaly.py,
  config `site.business_hours`, rolled into hourly metrics).
- The exit_zone-on-track-loss edge case is FIXED in edge/pipeline/zones.py.
- Staff/visitor split: zone type `staff` + `actor_class` on sessions,
  classified at ROLLUP time by zone dominance (scripts/rollup.py). Staff are
  excluded from visitor metrics; hourly `staff_sessions`/`staff_dwell_s`.
  Migration 003 written; apply it live before relying on the split.
- First real CCTV run: SIMS counter clips (data/samples/a|b|c.MP4) with
  edge/config.sims.yaml; classification verified visually.

- Phase 3 DONE, Phase 4 BUILT (all items), Phase 5 STARTED
  (simon_site_summary RPC). Phase 2 exit and everything after wait on the
  site: recorder model/RTSP URL, an edge box, longer floor footage.
  Full status per phase: docs/PHASES.md.

## Roadmap (phases have exit criteria — see docs/PHASES.md)

Phase 2 edge pipeline -> Phase 3 dashboard + polygon editor -> Phase 4
hardening -> Phase 5 SIMON integration -> Phase 6 advanced perception
(ANPR, Re-ID, pose/action, staff attendance, delivery verification, DVS module).

## Conventions

- Python 3.12, type hints where practical, no heavy deps in the zone/event
  layer (pure stdlib geometry).
- pip installs need `--break-system-packages` in some environments.
- Update PROGRESS.md at every meaningful milestone.
- Update this list of dates: schema frozen 2026-08-05.

# Phase Plan (each phase gates on exit criteria)

## Phase 1 — Foundation ✅ DONE
Schema, simulator, rollups. Exit: data model stable, metrics correct. MET 2026-08-05.

## Phase 2 — Edge Pipeline (CURRENT)
Step 1: recorded video (validated on sample footage; SIMS footage next).
Step 2: live RTSP — continuous run, reconnects, dropped-frame monitoring.
Include: after-hours anomaly alerts (near-free on this pipeline).
Include: `staff` zone type + session actor_class so staff never count as
visitors (built 2026-09-09; see docs/VISION_INTELLIGENCE.md s.4).
Exit: one week of production data; counts match manual spot checks.
Est: 2–3 weeks.

## Phase 3 — Dashboard & Configuration
Next.js views over rollups; polygon zone editor pushing config to edge
(DONE 2026-09-09: editor saves to Supabase, edge pulls + hot-swaps).
Exit: non-developers configure cameras; metrics near-real-time. Est: 2–3 weeks.

## Phase 4 — Production Hardening (STARTED 2026-09-09)
Multi-camera (done: run_site.py), heartbeat staleness on dashboard (done),
password gate (done), deploy packaging + doctor preflight (done), rollup
job on the edge box via systemd timer (done), alert detection in Supabase
via pg_cron (done), alert delivery channel, logging.
Exit: unattended operation; failures auto-detected. Est: 1.5–2 weeks.

## Phase 5 — SIMON Integration
SIMON queries production tables; answers traffic/occupancy/trend questions.
Exit: responses grounded in validated metrics; no AI in counting path.
Est: 1–2 weeks.

## Phase 6 — Advanced Perception (feature-by-feature, revenue-justified)
ANPR -> delivery verification -> staff attendance -> DVS module ->
Re-ID -> pose/action -> predictive layer. Est: 6–10 weeks total.

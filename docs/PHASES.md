# Phase Plan (each phase gates on exit criteria)

Status reviewed 2026-09-09. Legend: DONE / BUILT (code complete, awaiting
real-world validation) / BLOCKED (needs something only the site can give).

## Phase 1 — Foundation: DONE
Schema, simulator, rollups. Exit: data model stable, metrics correct.
MET 2026-08-05. Schema has since grown by migrations 003-008 (staff actor
class, zone soft-delete, peak occupancy, alerts + delivery, SIMON summary);
all applied live and backward compatible.

## Phase 2 — Edge Pipeline: BUILT, exit BLOCKED on site
- Step 1 recorded video: DONE. Sample footage + three real SIMS counter
  clips through the production path; staff/visitor split verified.
- Step 2 live RTSP: code complete (rtsp.py reconnects, health status,
  heartbeats, run_site.py per-camera supervisor, config_sync zone pull),
  smoke-validated on video only.
- After-hours + restricted-zone anomalies: DONE (now also raise alerts).
- `staff` zone type + actor_class: DONE (2026-09-09).
Exit criteria: one week of production data; counts match manual spot
checks (measure with scripts/spot_check.py: >= 10 checks, median abs
error <= 10%). NOT MET. Needs: recorder brand/model -> RTSP URL, an edge box on
the site LAN (edge/deploy/install.sh + doctor.py are ready), longer
showroom-floor footage for dwell/session checks.

## Phase 3 — Dashboard & Configuration: DONE (validation pending)
- Overview (KPIs incl. staff sessions, alerts panel, camera health with
  staleness), Occupancy (peak per hour, weekday x hour heatmap), Trends,
  Zone editor (draw, save to Supabase, retire), Cameras (add/edit/activate).
- Exit criteria: non-developers configure cameras (cameras page + zone
  editor: YES, since 2026-09-09); metrics near-real-time (15-min rollup:
  YES). Remaining: a non-developer actually walks through camera + zone
  setup on the real site; the retire click-through was verified at DB
  level only (browser extension died mid-session).

## Phase 4 — Production Hardening: BUILT
- Multi-camera supervisor with restart backoff: DONE.
- Heartbeat staleness on the dashboard (offline / no_heartbeat): DONE.
- Password gate (DASHBOARD_PASSWORD, Next 16 proxy): DONE.
- Deploy packaging: install.sh, hardened systemd unit, env template,
  doctor.py preflight: DONE.
- Rollup off the laptop: systemd timer on the edge box: DONE (a GitHub
  Actions variant was removed: no secrets in third-party services).
- Alert detection inside Supabase (pg_cron every minute, alerts table):
  DONE and verified live.
- Alert delivery (pg_net -> webhook URL in Supabase Vault; Telegram or any
  JSON webhook): DONE, dormant until the Vault secret is created.
- Structured logging (text/json, per-camera context): DONE.
Exit criteria: unattended operation; failures auto-detected. Detection
side MET (silent camera, stream stall, sync lag, anomalies all alert).
Unattended operation is unproven until the box runs a week on site.
Dashboard hosting: on the edge box via install.sh --with-dashboard (LAN,
password-gated); a public URL would need a reverse proxy/VPN, never a
hosting provider holding the service key. Raw-data retention: daily purge
(migration 009). Not done: RLS policies for a multi-tenant future.

## Phase 5 — SIMON Integration: STARTED
- Read contract: `simon_site_summary(site_id, days)` RPC (migration 008),
  service-role only. Returns totals, by-day, busiest hour, zone attention,
  open alerts, freshness (last heartbeat, last rollup hour) and explicit
  caveats. Verified live 2026-09-09. This is what SIMON calls; it never
  touches vision_events or video.
- Design: docs/VISION_INTELLIGENCE.md (actors, business-context
  connectors, per-vertical insight catalogue, grounding contract, action
  tiers).
- SIMON side DONE 2026-09-09 (repo ~/Desktop/simon, docs/VISION.md there):
  get_footfall_summary tool in the analyst agent, footfall in the morning
  briefing, /api/webhooks/vision for alerts. Verified live end to end.
Remaining:
1. Deploy SIMON to a reachable URL and set the Vision Vault secret so
   alerts flow (detection already works).
2. First business-context join DONE 2026-09-09: get_footfall_summary
   returns `conversion` = SIMON transactions / Vision visitors for the
   same window, computed deterministically in SIMON (computeConversion).
3. Answer audit: simon/src/scripts/verify-vision-analyst.ts runs footfall
   questions through the real analyst and checks tool use, voiced
   caveats and cost. Extend to 20 questions once real footfall exists.
Exit criteria: responses grounded in validated metrics; no AI in the
counting path. The second half already holds by construction.

## Phase 6 — Advanced Perception: NOT STARTED (needs site footage)
Order stays revenue-justified, each as a new detector head on the same
edge box emitting into the same outbox (method: docs/VISION_INTELLIGENCE.md
s.10, prototype with a VLM on site-local clips, then a specialised model):
1. Vehicles + ANPR -> delivery verification (needs a gate/bay camera).
2. Goods/asset heads (warehouse flow).
3. Staff attendance (consent-based Re-ID).
4. Pose / PPE (safety).
5. Livestock (farm vertical).
6. Predictive layer over the rollups.
Nothing here can start without footage from the relevant camera; the
architecture does not change for any of them.

## Phase 7 — Multi-vertical templates: PLANNED
Site created from a template (retail / warehouse / factory / farm) that
pre-defines zone types, rollup views and the insight catalogue SIMON may
draw from. Depends on Phase 5 and the first Phase 6 head.

## What only the site can unblock (as of 2026-09-09)
- Recorder brand/model and the RTSP URL format.
- An edge box on the LAN (or a laptop as a stand-in) to run install.sh.
- Longer footage (>= 2 min) from the showroom floor.
- A person to walk through camera + zone setup without a developer.
- Provider choice for alert delivery (Telegram is the simplest); the
  secret goes into Supabase Vault via the SQL editor, never into the repo.

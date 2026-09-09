# Canonical Architecture

Video source (pick one path):
  A) IP camera direct (Hikvision, Dahua)      — cleanest
  B) NVR/DVR channel (existing recorder)       — most common real deployment
  C) V380-type consumer cam                    — verify RTSP/ONVIF first

        -> one RTSP stream over LAN ->

EDGE AI BOX (on site — video never leaves):
  YOLO11 detection -> ByteTrack tracking -> Zone + Event engine
  -> SQLite outbox buffer (offline-first)

        -> JSON events sync when online ->

Supabase (Postgres): vision_events (raw, append-only)
        -> Rollup job (Inngest/cron) ->
visitor_sessions + site_metrics_hourly

        -> read by ->

Dashboard (Phase 3) and SIMON (Phase 5). Rollups only, never raw events.

## Why this shape
- Edge boundary = bandwidth answer + outage resilience + NDPA privacy posture.
- Advanced features (ANPR, Re-ID, pose/action, staff attendance, delivery
  verification, DVS) plug into existing boxes; the architecture never changes.

## Layer stack -> phase mapping
L1 Detection (P2) | L2 Tracking (P2) | L3 Re-ID (P6) | L4 Pose (P6)
L5 Action (P6) | L6 Zones (P2) | L7 Events (P2) | L8 Analytics (P1, done)
L9 Business Intelligence = SIMON (P5)

See docs/VISION_INTELLIGENCE.md for the intelligence layer: actor classes
(staff/customer/vehicle/goods), the business-context connectors SIMON joins
against, the per-vertical insight catalogue (retail, warehouse, factory,
farm), the grounding contract and action tiers.

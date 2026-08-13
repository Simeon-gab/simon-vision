# Dashboard (Phase 3)

Next.js app over the rollup tables (`site_metrics_hourly`, `visitor_sessions`,
`edge_heartbeats`). **Reads rollups only — never raw `vision_events`.**

## Pages

- `/` — Overview: visitors/hour, avg dwell, counter reach, walkouts, anomalies,
  zone attention, camera health chips. Ships with a deterministic demo dataset
  until Supabase is configured.
- `/zones` — Polygon zone editor: load a camera reference frame, draw zones in
  normalized 0..1 coords, export YAML for `edge/config.yaml`. Direct config push
  to edge boxes arrives with Supabase sync.

## Data provider

Set these in `.env.local` to switch from demo data to live rollups:

```
NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT.supabase.co
SUPABASE_SERVICE_KEY=...        # server-side only
SIMON_SITE_ID=<site uuid>
SIMON_SITE_NAME=SIMS Showroom
```

## Dev

```bash
npm run dev     # http://localhost:3000
npm run build   # type-check + production build
```

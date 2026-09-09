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
DASHBOARD_PASSWORD=...          # optional; when set, every page needs a sign-in
```

## Pages

Overview (KPIs, open alerts, camera health), Occupancy (peak per hour,
weekday x hour heatmap), Trends, Zone editor (draw + save to Supabase),
Cameras (add/edit/activate; RTSP passwords masked in the list).

## Access

With `DASHBOARD_PASSWORD` set, `src/proxy.ts` redirects every page to
`/login` until a session cookie (SHA-256 of the password) is present; `/logout`
clears it. Rotating the password signs everyone out. Unset = open, for
localhost only. Camera chips on the overview derive `offline` when the last
heartbeat is older than 3 minutes, whatever the edge last reported.

## Dev

```bash
npm run dev     # http://localhost:3000
npm run build   # type-check + production build
```

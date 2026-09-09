# SIMON tool contract: `vision_site_summary`

> Implemented in the SIMON repo as `get_footfall_summary`
> (`src/lib/ai/tools/vision.ts`); see `docs/VISION.md` there. This page
> stays as the contract the Vision side guarantees.

How the SIMON assistant reads SIMON Vision. One tool, one RPC, no raw
events, no video. This is the Phase 5 integration surface; the assistant
lives in its own codebase and only needs this page.

## The call

Supabase RPC `simon_site_summary(p_site_id uuid, p_days int)` on the Vision
project, with the **service role key** (the function is revoked from anon
and authenticated). From any Supabase client:

```python
client.rpc("simon_site_summary", {"p_site_id": SITE_ID, "p_days": 7}).execute().data
```

`p_days` is 1..92, counted back from today in the site's own timezone.

## The tool definition (for the assistant's tool list)

```json
{
  "name": "vision_site_summary",
  "description": "Footfall, occupancy, dwell, counter reach, zone attention and open alerts for one site over the last N days, from validated hourly rollups. Returns freshness and caveats that MUST be repeated to the user.",
  "input_schema": {
    "type": "object",
    "properties": {
      "site_id": { "type": "string", "description": "Site UUID" },
      "days": { "type": "integer", "minimum": 1, "maximum": 92, "default": 7 }
    },
    "required": ["site_id"]
  }
}
```

## What comes back

| Field | Meaning |
|---|---|
| `site` | id, name, timezone |
| `window` | days, from, to (site-local day boundaries) |
| `source` | the tables used; always rollups, alerts, heartbeats |
| `freshness` | `generated_at`, `last_heartbeat`, `last_rollup_hour` |
| `totals` | visitors, staff_sessions, peak_occupancy, avg_dwell_s, counter_reach_rate, walkout_rate, anomalies, hours_with_traffic |
| `busiest_hour` | site-local hour with most arrivals, or null |
| `by_day` | date, visitors, peak_occupancy, staff_sessions |
| `zone_attention` | zone, visits, total_dwell_s, most attention first |
| `patterns` | by_weekday (avg visitors per day, days in window), busiest_weekday, by_hour (avg visitors per day at that hour), busiest_hour_of_day |
| `staffing` | staff_zone_configured, hours_with_traffic, hours_without_staff, coverage_gap_rate (null when no staff zone) |
| `open_alerts` | kind, severity, camera, opened_at, acknowledged |
| `caveats` | plain-English limits on the data; may be empty |

Visitors never include staff. Everything is per-visit and anonymous.

## Rules the assistant must follow (grounding contract)

1. Answer only from fields in the response. If a number is not there, say
   the data does not exist rather than estimating.
2. Name the window and the site in the answer ("SIMS Showroom, last 7
   days").
3. Repeat every caveat that affects the answer, in the assistant's own
   words. A caveat about a silent edge box or a stale rollup hour comes
   BEFORE any number.
4. Observation and inference stay separate: "the counter zone had the most
   dwell" is data; "customers may be waiting to be served" is a guess and
   is labelled as one.
5. Never call anything else in the Vision project. No `vision_events`, no
   `zones`, no `cameras`.
6. Never trigger an action. Recommend, and let a person decide (action
   tiers in docs/VISION_INTELLIGENCE.md s.9).

## Example

Question: "How busy was the showroom this week?"

Response fields used: `totals.visitors`, `busiest_hour`, `by_day`,
`caveats`.

Answer shape: "SIMS Showroom, last 7 days: 11 visitors arrived, busiest
hour Tuesday 09:00 with 8. Only 2 of the 7 days have data and the edge box
has never sent a heartbeat, so this is not yet a full picture."

## Try it locally

```bash
python scripts/simon_summary.py            # prints the summary for SITE_ID in .env
python scripts/simon_summary.py --days 30
```

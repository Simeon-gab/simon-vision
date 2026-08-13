"""
Production rollup: vision_events (Supabase) -> visitor_sessions +
site_metrics_hourly, upserted back into Supabase. Reuses the validated
Phase 1 rollup logic unchanged by staging fetched rows in an in-memory
SQLite mirror. Idempotent: re-running upserts the same keys.

This is the job that later runs on a schedule (Inngest/cron).

Usage: python scripts/rollup_supabase.py [days_back=35]
"""

import json
import os
import pathlib
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rollup
from sync_once import load_env_file, ROOT


def main():
    load_env_file(ROOT / ".env")
    load_env_file(ROOT / "dashboard" / ".env.local")
    url = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_KEY")
    site_id = os.environ.get("SITE_ID") or os.environ.get("SIMON_SITE_ID")
    if not url or not key or not site_id:
        raise SystemExit("need SUPABASE url/key and SITE_ID/SIMON_SITE_ID in env")

    from supabase import create_client
    client = create_client(url, key)

    # Zone names for session journeys come from config (the zones table).
    zones = client.table("zones").select("zone_id,name").eq("site_id", site_id).execute()
    rollup.ZONE_NAMES = {z["zone_id"]: z["name"] for z in zones.data}

    days = int(sys.argv[1]) if len(sys.argv) > 1 else 35
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    events = (
        client.table("vision_events")
        .select("track_id,event_type,zone_id,ts,metadata,site_id")
        .eq("site_id", site_id)
        .gte("ts", since)
        .order("ts")
        .execute()
    )

    # Stage in an in-memory mirror so build_sessions/count_anomalies run as-is.
    db = sqlite3.connect(":memory:")
    db.execute("""create table vision_events (
        track_id text, event_type text, zone_id text, ts text, metadata text)""")
    db.executemany(
        "insert into vision_events values (?,?,?,?,?)",
        [(e["track_id"], e["event_type"], e["zone_id"], e["ts"],
          e["metadata"] if isinstance(e["metadata"], str) else json.dumps(e["metadata"]))
         for e in events.data],
    )

    # rollup.build_sessions selects specific columns; align query shape.
    sessions = rollup.build_sessions(db)
    hourly = rollup.build_hourly(sessions, anomalies=rollup.count_anomalies(db))

    if sessions:
        client.table("visitor_sessions").upsert(
            [
                {
                    "site_id": site_id,
                    "track_id": s["track_id"],
                    "entry_time": s["entry"],
                    "exit_time": s["exit"],
                    "total_dwell_s": s["total_dwell_s"],
                    "zone_sequence": s["zone_sequence"],
                    "zone_dwell": s["zone_dwell"],
                    "queued": s["queued"],
                    "queue_wait_s": s["queue_wait_s"],
                    "abandoned_queue": s["abandoned_queue"],
                    "engaged_by_staff": s["engaged_by_staff"],
                    "time_to_engagement_s": s["time_to_engagement_s"],
                }
                for s in sessions
            ],
            on_conflict="site_id,track_id,entry_time",
        ).execute()

    if hourly:
        client.table("site_metrics_hourly").upsert(
            [
                {
                    "site_id": site_id,
                    "hour": m["hour_iso"],
                    "traffic_in": m["traffic_in"],
                    "traffic_out": m["traffic_in"],
                    "unique_visitors": m["traffic_in"],
                    "avg_dwell_s": m["avg_dwell_s"],
                    "zone_dwell": m["zone_dwell"],
                    "counter_reach_rate": m["counter_reach_rate"],
                    "walkout_rate": m["walkout_rate"],
                    "queue_abandon_rate": m["queue_abandon_rate"],
                    "anomalies": m["anomalies"],
                }
                for m in hourly
            ],
            on_conflict="site_id,hour",
        ).execute()

    print(f"rolled up {len(events.data)} events -> "
          f"{len(sessions)} sessions, {len(hourly)} hourly rows")


if __name__ == "__main__":
    main()

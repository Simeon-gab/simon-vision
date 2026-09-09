"""
Production rollup: vision_events (Supabase) -> visitor_sessions +
site_metrics_hourly, upserted back into Supabase. Reuses the validated
Phase 1 rollup logic unchanged by staging fetched rows in an in-memory
SQLite mirror. Idempotent: re-running upserts the same keys.

Runs on a schedule on the edge box (edge/deploy/simon-vision-rollup.timer,
every 15 min); the dev laptop's Task Scheduler job is the same thing. One
site if SITE_ID is set, otherwise every row in `sites`.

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

MIGRATION_003_SESSION_COLS = ("actor_class",)
MIGRATION_003_HOURLY_COLS = ("staff_sessions", "staff_dwell_s", "peak_occupancy")


def upsert_with_fallback(client, table, rows, on_conflict, optional_cols):
    """Upsert rows; if the live schema lacks the optional columns (migration
    not applied yet), retry without them and warn. Never silently drops
    data the schema *can* hold."""
    try:
        client.table(table).upsert(rows, on_conflict=on_conflict).execute()
        return
    except Exception as e:  # postgrest APIError carries the message
        msg = str(e)
        if not any(c in msg for c in optional_cols):
            raise
    print(f"WARNING: {table} lacks {optional_cols} -> apply the pending "
          f"supabase/migrations. Upserting without them.")
    stripped = [{k: v for k, v in r.items() if k not in optional_cols} for r in rows]
    client.table(table).upsert(stripped, on_conflict=on_conflict).execute()


def sites_to_roll(site_rows: list[dict], pinned: str | None) -> list[str]:
    """SITE_ID pins one site (must exist); otherwise every site."""
    ids = [s["site_id"] for s in site_rows]
    if pinned:
        if pinned not in ids:
            raise SystemExit(f"SITE_ID {pinned} not in sites table")
        return [pinned]
    return ids


def rollup_site(client, site_id: str, days: int) -> tuple[int, int, int]:
    zones = (client.table("zones").select("zone_id,name,zone_type")
             .eq("site_id", site_id).execute())
    rollup.ZONE_NAMES = {z["zone_id"]: z["name"] for z in zones.data}
    rollup.ZONE_TYPES = {z["zone_id"]: z["zone_type"] for z in zones.data}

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

    sessions = rollup.build_sessions(db)
    hourly = rollup.build_hourly(sessions, anomalies=rollup.count_anomalies(db))

    session_rows = [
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
            "actor_class": s["actor_class"],
        }
        for s in sessions
    ]
    hourly_rows = [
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
            "staff_sessions": m["staff_sessions"],
            "staff_dwell_s": m["staff_dwell_s"],
            "peak_occupancy": m["peak_occupancy"],
        }
        for m in hourly
    ]
    if session_rows:
        upsert_with_fallback(client, "visitor_sessions", session_rows,
                             "site_id,track_id,entry_time", MIGRATION_003_SESSION_COLS)
    if hourly_rows:
        upsert_with_fallback(client, "site_metrics_hourly", hourly_rows,
                             "site_id,hour", MIGRATION_003_HOURLY_COLS)
    return len(events.data), len(sessions), len(hourly)


def main():
    load_env_file(ROOT / ".env")
    load_env_file(ROOT / "dashboard" / ".env.local")
    url = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_KEY")
    pinned = os.environ.get("SITE_ID") or os.environ.get("SIMON_SITE_ID") or None
    if not url or not key:
        raise SystemExit("need SUPABASE_URL and SUPABASE_SERVICE_KEY in env")
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 35

    from supabase import create_client
    client = create_client(url, key)
    sites = client.table("sites").select("site_id,name").execute().data
    for site_id in sites_to_roll(sites, pinned):
        name = next(s["name"] for s in sites if s["site_id"] == site_id)
        n_ev, n_se, n_h = rollup_site(client, site_id, days)
        print(f"{name}: rolled up {n_ev} events -> {n_se} sessions, {n_h} hourly rows")


if __name__ == "__main__":
    main()

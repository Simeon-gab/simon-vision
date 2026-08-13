"""
One-shot outbox sync: drain the local SQLite outbox to Supabase, then exit.
Same semantics as buffer.sync_loop (rows marked synced only after 2xx),
for tests and manual pushes. Credentials come from env or dashboard/.env.local
(SUPABASE_SERVICE_KEY / NEXT_PUBLIC_SUPABASE_URL); values are never printed.

Usage: python scripts/sync_once.py <outbox.db>
"""

import json
import os
import pathlib
import sqlite3
import sys

BATCH = 500
ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_env_file(path: pathlib.Path):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main():
    load_env_file(ROOT / ".env")
    load_env_file(ROOT / "dashboard" / ".env.local")
    url = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise SystemExit("SUPABASE_SERVICE_KEY / URL not set (env or dashboard/.env.local)")

    from supabase import create_client
    client = create_client(url, key)
    db = sqlite3.connect(sys.argv[1])

    shipped = {"event": 0, "heartbeat": 0}
    while True:
        rows = db.execute(
            "select id, kind, payload from outbox where synced = 0 order by id limit ?",
            (BATCH,)).fetchall()
        if not rows:
            break
        events = [json.loads(p) for _, k, p in rows if k == "event"]
        beats = [json.loads(p) for _, k, p in rows if k == "heartbeat"]
        if events:
            client.table("vision_events").insert(events).execute()
        if beats:
            client.table("edge_heartbeats").insert(beats).execute()
        db.executemany("update outbox set synced = 1 where id = ?",
                       [(r[0],) for r in rows])
        db.commit()
        shipped["event"] += len(events)
        shipped["heartbeat"] += len(beats)

    print(f"synced: {shipped['event']} events, {shipped['heartbeat']} heartbeats")
    print(f"outbox remaining: "
          f"{db.execute('select count(*) from outbox where synced=0').fetchone()[0]}")


if __name__ == "__main__":
    main()

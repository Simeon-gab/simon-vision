"""
LocalBuffer: SQLite-backed outbox. Events are ALWAYS written locally first,
then a sync worker ships batches to Supabase when internet is available.
NEPA outage, ISP outage, Supabase downtime — nothing loses data.

Run sync as a separate thread or systemd timer:  python -m buffer --sync
"""

import json
import sqlite3
import time
import os

import log

BATCH = 500


class LocalBuffer:
    def __init__(self, path: str):
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("""create table if not exists outbox (
            id integer primary key autoincrement,
            kind text not null,             -- 'event' | 'heartbeat'
            payload text not null,
            synced integer not null default 0,
            created_at text not null default (datetime('now'))
        )""")
        try:  # migrate pre-created_at databases in place
            self.db.execute("alter table outbox add column created_at text "
                            "not null default (datetime('now'))")
        except sqlite3.OperationalError:
            pass  # column already exists
        self.db.execute("create index if not exists idx_outbox_synced on outbox(synced)")
        self.db.commit()

    def put(self, event: dict):
        self._insert("event", event)

    def put_heartbeat(self, hb: dict):
        self._insert("heartbeat", hb)

    def _insert(self, kind: str, payload: dict):
        self.db.execute("insert into outbox (kind, payload) values (?, ?)",
                        (kind, json.dumps(payload)))
        self.db.commit()

    def depth(self) -> int:
        return self.db.execute("select count(*) from outbox where synced = 0").fetchone()[0]


def trim_synced(db, older_than_days: int = 7) -> int:
    """Delete synced rows older than N days. Unsynced rows are NEVER deleted,
    no matter how old — offline weeks must lose nothing."""
    cur = db.execute(
        "delete from outbox where synced = 1 "
        "and created_at < datetime('now', ?)", (f"-{older_than_days} days",))
    db.commit()
    return cur.rowcount


def sync_loop(buffer_path: str, supabase_url: str, supabase_key: str, interval_s: int = 15):
    """Ship unsynced rows in batches; mark synced only after 2xx from Supabase."""
    from supabase import create_client
    client = create_client(supabase_url, supabase_key)
    db = sqlite3.connect(buffer_path)
    last_trim = 0.0

    while True:
        if time.time() - last_trim >= 3600:
            last_trim = time.time()
            n = trim_synced(db)
            if n:
                log.info("sync", "trimmed synced rows older than 7 days", rows=n)
        rows = db.execute(
            "select id, kind, payload from outbox where synced = 0 order by id limit ?",
            (BATCH,)
        ).fetchall()

        if rows:
            events = [json.loads(p) for _, k, p in rows if k == "event"]
            beats  = [json.loads(p) for _, k, p in rows if k == "heartbeat"]
            try:
                if events:
                    client.table("vision_events").insert(events).execute()
                if beats:
                    client.table("edge_heartbeats").insert(beats).execute()
                ids = [r[0] for r in rows]
                db.executemany("update outbox set synced = 1 where id = ?",
                               [(i,) for i in ids])
                db.commit()
            except Exception as e:
                log.warn("sync", "offline or error, will retry", error=str(e))

        time.sleep(interval_s)

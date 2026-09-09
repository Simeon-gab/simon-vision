"""
Dev tool: roll up an edge outbox (SQLite, as written by --video runs) using
zone names/types from a config YAML, and print sessions with their actor
class. Lets you check staff/visitor classification on footage without
touching Supabase.

Usage: python scripts/rollup_outbox.py <outbox.db> <config.yaml>
"""

import json
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rollup


def load_zone_maps(config_path):
    import yaml
    cfg = yaml.safe_load(open(config_path, encoding="utf-8"))
    zones = cfg["camera"]["zones"]
    names = {z["zone_id"]: z["name"] for z in zones}
    types = {z["zone_id"]: z.get("type", "display") for z in zones}
    return names, types


def stage_outbox(outbox_path):
    src = sqlite3.connect(outbox_path)
    db = sqlite3.connect(":memory:")
    db.execute("""create table vision_events (
        track_id text, event_type text, zone_id text, ts text, metadata text)""")
    rows = []
    for (payload,) in src.execute("select payload from outbox where kind='event'"):
        e = json.loads(payload)
        rows.append((e["track_id"], e["event_type"], e["zone_id"], e["ts"],
                     e["metadata"] if isinstance(e["metadata"], str)
                     else json.dumps(e["metadata"])))
    db.executemany("insert into vision_events values (?,?,?,?,?)", rows)
    return db, len(rows)


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    outbox, config = sys.argv[1], sys.argv[2]
    rollup.ZONE_NAMES, rollup.ZONE_TYPES = load_zone_maps(config)
    db, n = stage_outbox(outbox)
    sessions = rollup.build_sessions(db)
    hourly = rollup.build_hourly(sessions, anomalies=rollup.count_anomalies(db))

    print(f"{outbox}: {n} events -> {len(sessions)} sessions")
    print(f"{'track':28} {'class':8} {'dwell':>6} {'staff%':>7}  zones")
    for s in sorted(sessions, key=lambda s: s["entry"]):
        zd = s["zone_dwell"]
        tot = sum(zd.values()) or 0
        frac = (s["staff_dwell_s"] / tot) if tot else 0.0
        print(f"{s['track_id']:28} {s['actor_class']:8} "
              f"{(s['total_dwell_s'] or 0):>5}s {frac:>6.0%}  "
              + ", ".join(f"{z}={d:.0f}s" for z, d in zd.items()))
    for m in hourly:
        print(f"\nhour {m['hour']}: visitors={m['traffic_in']} "
              f"staff_sessions={m['staff_sessions']} "
              f"staff_dwell={m['staff_dwell_s']}s "
              f"counter_reach={m['counter_reach_rate']:.0%}")


if __name__ == "__main__":
    main()

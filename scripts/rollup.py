"""
Rollup job: vision_events -> visitor_sessions -> site_metrics_hourly.

In production this runs as an Inngest/cron job against Supabase (same SQL,
Postgres syntax). Here it runs against the local SQLite test DB so the whole
chain is verifiable before any hardware exists.

These are THE numbers SIMON will answer questions from.
"""

import json
import sqlite3
from collections import defaultdict
from datetime import datetime

ZONE_NAMES = {
    "33333333-0000-0000-0000-000000000001": "entrance",
    "33333333-0000-0000-0000-000000000002": "e-bike-display",
    "33333333-0000-0000-0000-000000000003": "bike-display",
    "33333333-0000-0000-0000-000000000004": "spare-parts",
    "33333333-0000-0000-0000-000000000005": "counter",
    "33333333-0000-0000-0000-000000000006": "queue",
}

# zone_id -> zone_type. Only 'staff' matters to the rollup today; anything
# unmapped is treated as customer-facing floor.
ZONE_TYPES: dict[str, str] = {}

# A session whose zone dwell is at least this fraction inside staff-typed
# zones is classified as staff. Role-by-place, per visit — never identity.
STAFF_DOMINANCE = 0.5


def classify_actor(zone_dwell: dict, staff_dwell_s: float) -> str:
    total = sum(zone_dwell.values())
    if total > 0 and staff_dwell_s / total >= STAFF_DOMINANCE:
        return "staff"
    return "visitor"


def build_sessions(db):
    rows = db.execute(
        "select track_id, event_type, zone_id, ts, metadata from vision_events order by ts"
    ).fetchall()

    sessions = {}
    for track_id, etype, zone_id, ts, meta in rows:
        meta = json.loads(meta)
        s = sessions.setdefault(track_id, {
            "track_id": track_id, "entry": None, "exit": None,
            "zone_sequence": [], "zone_dwell": defaultdict(int),
            "queued": False, "queue_wait_s": None, "abandoned_queue": False,
            "engaged_by_staff": False, "time_to_engagement_s": None,
            "reached_counter": False, "staff_dwell_s": 0,
        })
        zname = ZONE_NAMES.get(zone_id)
        ztype = ZONE_TYPES.get(zone_id, "display")

        if etype == "enter_site":
            s["entry"] = ts
        elif etype == "exit_site":
            s["exit"] = ts
        elif etype == "enter_zone" and zname:
            if not s["zone_sequence"] or s["zone_sequence"][-1] != zname:
                s["zone_sequence"].append(zname)
            if zname == "counter":
                s["reached_counter"] = True
        elif etype == "exit_zone" and zname:
            s["zone_dwell"][zname] += meta.get("dwell_s", 0)
            if ztype == "staff":
                s["staff_dwell_s"] += meta.get("dwell_s", 0)
        elif etype == "queue_join":
            s["queued"] = True
        elif etype == "queue_leave":
            s["queue_wait_s"] = meta.get("wait_s")
            s["abandoned_queue"] = bool(meta.get("abandoned"))
        elif etype == "queue_served":
            s["queue_wait_s"] = meta.get("wait_s")
        elif etype == "staff_engage":
            s["engaged_by_staff"] = True
            s["time_to_engagement_s"] = meta.get("response_s")

    out = []
    for s in sessions.values():
        if not s["entry"]:
            continue
        entry = datetime.fromisoformat(s["entry"])
        exit_ = datetime.fromisoformat(s["exit"]) if s["exit"] else None
        zone_dwell = dict(s["zone_dwell"])
        out.append({
            **s,
            "entry_dt": entry,
            "total_dwell_s": int((exit_ - entry).total_seconds()) if exit_ else None,
            "zone_dwell": zone_dwell,
            "actor_class": classify_actor(zone_dwell, s["staff_dwell_s"]),
        })
    return out


def peak_occupancy_by_hour(sessions) -> dict:
    """Max concurrent VISITORS per hour bucket, from session entry/exit
    overlap. A session still open (no exit) counts only at its entry
    instant; the next idempotent rollup run corrects it once it closes."""
    from datetime import timedelta
    peaks = defaultdict(int)
    # Sweep per hour: +1 at entry, -1 at exit, sorted with exits first on ties.
    per_hour = defaultdict(list)
    for s in sessions:
        if s.get("actor_class") == "staff":
            continue
        start = s["entry_dt"]
        end = datetime.fromisoformat(s["exit"]) if s["exit"] else start
        if end < start:
            end = start
        h = start.replace(minute=0, second=0, microsecond=0)
        while h <= end:
            h_end = h + timedelta(hours=1)
            per_hour[h].append((max(start, h), +1))
            per_hour[h].append((min(end, h_end), -1))
            h = h_end
    for h, marks in per_hour.items():
        cur = peak = 0
        for _, d in sorted(marks, key=lambda m: (m[0], m[1])):
            cur += d
            peak = max(peak, cur)
        peaks[h] = peak
    return dict(peaks)


def count_anomalies(db):
    """Anomaly events per hour (they have no session semantics — a raw count
    feeds site_metrics_hourly.anomalies)."""
    out = defaultdict(int)
    for (ts,) in db.execute(
            "select ts from vision_events where event_type = 'anomaly'"):
        h = datetime.fromisoformat(ts).replace(minute=0, second=0, microsecond=0)
        out[h] += 1
    return dict(out)


def build_hourly(sessions, anomalies=None):
    hours = defaultdict(lambda: {
        "traffic_in": 0, "dwells": [], "reached_counter": 0,
        "walkouts": 0, "queued": 0, "abandoned": 0,
        "staff_sessions": 0, "staff_dwell_s": 0,
        "zone_dwell": defaultdict(lambda: {"visits": 0, "total_s": 0}),
    })
    for s in sessions:
        h = s["entry_dt"].replace(minute=0, second=0, microsecond=0)
        m = hours[h]
        if s.get("actor_class") == "staff":
            # Staff never count as traffic; their presence is its own metric.
            m["staff_sessions"] += 1
            m["staff_dwell_s"] += int(s["total_dwell_s"] or 0)
            continue
        m["traffic_in"] += 1
        if s["total_dwell_s"]:
            m["dwells"].append(s["total_dwell_s"])
        if s["reached_counter"]:
            m["reached_counter"] += 1
        if not s["reached_counter"] and not s["engaged_by_staff"]:
            m["walkouts"] += 1
        if s["queued"]:
            m["queued"] += 1
            if s["abandoned_queue"]:
                m["abandoned"] += 1
        for z, d in s["zone_dwell"].items():
            m["zone_dwell"][z]["visits"] += 1
            m["zone_dwell"][z]["total_s"] += d

    anomalies = anomalies or {}
    peaks = peak_occupancy_by_hour(sessions)
    result = []
    for h in sorted(set(hours) | set(anomalies)):
        m = hours[h]
        n = m["traffic_in"]
        result.append({
            "hour": h.strftime("%H:00"),
            "hour_iso": h.isoformat(),   # full timestamp, for DB upserts
            "anomalies": anomalies.get(h, 0),
            "traffic_in": n,
            "staff_sessions": m["staff_sessions"],
            "staff_dwell_s": m["staff_dwell_s"],
            "peak_occupancy": peaks.get(h, 0),
            "avg_dwell_s": int(sum(m["dwells"]) / len(m["dwells"])) if m["dwells"] else 0,
            "counter_reach_rate": round(m["reached_counter"] / n, 3) if n else 0,
            "walkout_rate": round(m["walkouts"] / n, 3) if n else 0,
            "queue_abandon_rate": round(m["abandoned"] / m["queued"], 3) if m["queued"] else 0,
            "zone_dwell": {
                z: {"visits": v["visits"], "avg_dwell_s": v["total_s"] // max(v["visits"], 1)}
                for z, v in m["zone_dwell"].items()
            },
        })
    return result


if __name__ == "__main__":
    db = sqlite3.connect("simon_vision_test.db")
    sessions = build_sessions(db)
    hourly = build_hourly(sessions, anomalies=count_anomalies(db))

    print(f"\n=== {len(sessions)} visitor sessions rolled up ===\n")
    print(f"{'Hour':6} {'In':>4} {'AvgDwell':>9} {'CounterRt':>10} {'Walkout':>8} {'QAbandon':>9}")
    for m in hourly:
        print(f"{m['hour']:6} {m['traffic_in']:>4} {m['avg_dwell_s']:>8}s "
              f"{m['counter_reach_rate']:>10.1%} {m['walkout_rate']:>7.1%} "
              f"{m['queue_abandon_rate']:>8.1%}")

    day_total = sum(m["traffic_in"] for m in hourly)
    served = sum(1 for s in sessions if s["reached_counter"])
    walk = sum(1 for s in sessions if not s["reached_counter"] and not s["engaged_by_staff"])
    aband = sum(1 for s in sessions if s["abandoned_queue"])
    print(f"\nDay: {day_total} visitors | {served} reached counter "
          f"({served/day_total:.0%}) | {walk} walked out unengaged "
          f"({walk/day_total:.0%}) | {aband} abandoned queue")

    # Zone attention ranking — the "which products draw attention" answer
    zt = defaultdict(int)
    for s in sessions:
        for z, d in s["zone_dwell"].items():
            if z not in ("entrance", "queue", "counter"):
                zt[z] += d
    print("\nZone attention (total dwell):")
    for z, t in sorted(zt.items(), key=lambda x: -x[1]):
        print(f"  {z:16} {t//60} min")

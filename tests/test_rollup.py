import sys, pathlib, sqlite3, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import rollup
from rollup import build_sessions, build_hourly, count_anomalies


def _mkdb():
    db = sqlite3.connect(":memory:")
    db.execute("""create table vision_events (
        event_id text, site_id text, camera_id text, zone_id text,
        track_id text, event_type text, ts text, metadata text)""")
    return db


def _ev(db, tid, etype, ts, zone_id=None, meta=None):
    db.execute("insert into vision_events values (?,?,?,?,?,?,?,?)",
               ("e", "s", "c", zone_id, tid, etype, ts, json.dumps(meta or {})))


COUNTER = "33333333-0000-0000-0000-000000000005"
QUEUE = "33333333-0000-0000-0000-000000000006"


def test_session_and_hourly():
    db = _mkdb()
    _ev(db, "t1", "enter_site", "2026-08-01T10:00:00")
    _ev(db, "t1", "enter_zone", "2026-08-01T10:00:05", QUEUE)
    _ev(db, "t1", "queue_join", "2026-08-01T10:00:05", QUEUE)
    _ev(db, "t1", "queue_served", "2026-08-01T10:01:05", QUEUE, {"wait_s": 60})
    _ev(db, "t1", "enter_zone", "2026-08-01T10:01:10", COUNTER)
    _ev(db, "t1", "exit_zone", "2026-08-01T10:03:10", COUNTER, {"dwell_s": 120})
    _ev(db, "t1", "exit_site", "2026-08-01T10:03:20")
    _ev(db, "t2", "enter_site", "2026-08-01T10:10:00")
    _ev(db, "t2", "exit_site", "2026-08-01T10:11:00")
    db.commit()

    sessions = build_sessions(db)
    assert len(sessions) == 2
    s1 = next(s for s in sessions if s["track_id"] == "t1")
    assert s1["reached_counter"] and s1["queued"] and s1["queue_wait_s"] == 60
    assert s1["total_dwell_s"] == 200

    hourly = build_hourly(sessions)
    assert hourly[0]["traffic_in"] == 2
    assert hourly[0]["counter_reach_rate"] == 0.5
    assert hourly[0]["walkout_rate"] == 0.5


def test_anomalies_counted_per_hour():
    db = _mkdb()
    _ev(db, "t1", "enter_site", "2026-08-01T22:00:00")
    _ev(db, "t1", "anomaly", "2026-08-01T22:00:00", meta={"kind": "after_hours"})
    _ev(db, "t1", "anomaly", "2026-08-01T23:30:00", meta={"kind": "after_hours"})
    _ev(db, "t1", "exit_site", "2026-08-01T23:40:00")
    db.commit()

    sessions = build_sessions(db)
    hourly = build_hourly(sessions, anomalies=count_anomalies(db))
    by_hour = {m["hour"]: m["anomalies"] for m in hourly}
    assert by_hour == {"22:00": 1, "23:00": 1}
    # 23:00 row exists purely from the anomaly — no session started that hour
    h23 = next(m for m in hourly if m["hour"] == "23:00")
    assert h23["traffic_in"] == 0


STAFF = "33333333-0000-0000-0000-000000000009"


def test_staff_zone_dominance_sets_actor_class_and_splits_hourly(monkeypatch):
    monkeypatch.setitem(rollup.ZONE_NAMES, STAFF, "staff-area")
    monkeypatch.setattr(rollup, "ZONE_TYPES", {STAFF: "staff"})
    db = _mkdb()
    # Staff: whole visit behind the counter
    _ev(db, "st", "enter_site", "2026-08-01T10:00:00")
    _ev(db, "st", "enter_zone", "2026-08-01T10:00:00", STAFF)
    _ev(db, "st", "exit_zone", "2026-08-01T10:30:00", STAFF, {"dwell_s": 1800})
    _ev(db, "st", "exit_site", "2026-08-01T10:30:00")
    # Visitor: reaches the counter, briefly leans into the staff zone
    _ev(db, "v1", "enter_site", "2026-08-01T10:05:00")
    _ev(db, "v1", "enter_zone", "2026-08-01T10:05:00", COUNTER)
    _ev(db, "v1", "exit_zone", "2026-08-01T10:07:00", COUNTER, {"dwell_s": 120})
    _ev(db, "v1", "enter_zone", "2026-08-01T10:07:00", STAFF)
    _ev(db, "v1", "exit_zone", "2026-08-01T10:07:10", STAFF, {"dwell_s": 10})
    _ev(db, "v1", "exit_site", "2026-08-01T10:07:10")
    # Visitor with no zone dwell at all stays a visitor
    _ev(db, "v2", "enter_site", "2026-08-01T10:20:00")
    _ev(db, "v2", "exit_site", "2026-08-01T10:21:00")
    db.commit()

    by_id = {s["track_id"]: s for s in build_sessions(db)}
    assert by_id["st"]["actor_class"] == "staff"
    assert by_id["v1"]["actor_class"] == "visitor"
    assert by_id["v2"]["actor_class"] == "visitor"

    h = build_hourly(list(by_id.values()))[0]
    assert h["traffic_in"] == 2                 # staff excluded from traffic
    assert h["staff_sessions"] == 1
    assert h["staff_dwell_s"] == 1800
    assert h["counter_reach_rate"] == 0.5       # v1 of the two visitors
    assert "staff-area" not in h["zone_dwell"] or h["zone_dwell"]["staff-area"]["visits"] == 1


def test_classify_actor_threshold():
    assert rollup.classify_actor({"a": 50, "b": 50}, 50) == "staff"   # exactly 50%
    assert rollup.classify_actor({"a": 60, "b": 40}, 40) == "visitor"
    assert rollup.classify_actor({}, 0) == "visitor"


def test_peak_occupancy_counts_overlap_per_hour_and_excludes_staff():
    db = _mkdb()
    # 10:00-10:30, 10:10-10:40, 10:20-11:20  -> three overlap 10:20-10:30
    _ev(db, "a", "enter_site", "2026-08-01T10:00:00"); _ev(db, "a", "exit_site", "2026-08-01T10:30:00")
    _ev(db, "b", "enter_site", "2026-08-01T10:10:00"); _ev(db, "b", "exit_site", "2026-08-01T10:40:00")
    _ev(db, "c", "enter_site", "2026-08-01T10:20:00"); _ev(db, "c", "exit_site", "2026-08-01T11:20:00")
    # touching intervals do not overlap: exit at 11:20 == entry at 11:20
    _ev(db, "d", "enter_site", "2026-08-01T11:20:00"); _ev(db, "d", "exit_site", "2026-08-01T11:50:00")
    db.commit()
    sessions = build_sessions(db)
    sessions.append({**sessions[0], "track_id": "staff", "actor_class": "staff",
                     "entry": "2026-08-01T10:00:00", "exit": "2026-08-01T11:59:00",
                     "entry_dt": sessions[0]["entry_dt"]})
    peaks = rollup.peak_occupancy_by_hour(sessions)
    by_hour = {h.strftime("%H:00"): p for h, p in peaks.items()}
    assert by_hour == {"10:00": 3, "11:00": 1}
    hourly = build_hourly(sessions)
    assert [m["peak_occupancy"] for m in hourly] == [3, 1]

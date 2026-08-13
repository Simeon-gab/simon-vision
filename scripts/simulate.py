"""
Simulator: generates realistic vision_events for a SIMS-like showroom day,
so the rollup jobs, metrics, and (later) SIMON's query layer can be built
and tested with zero hardware.

Models real behavior patterns:
- Traffic curve: quiet morning, lunch bump, Saturday-style afternoon peak
- Visitor archetypes: browser, serious buyer, quick-errand, walk-out
- Queue dynamics at the counter, with abandonment when waits grow
- Staff engagement with variable response times
"""

import json
import random
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

SITE_ID = "11111111-1111-1111-1111-111111111111"
CAMERA_ID = "22222222-2222-2222-2222-222222222222"

ZONES = {
    "entrance":       "33333333-0000-0000-0000-000000000001",
    "e-bike-display": "33333333-0000-0000-0000-000000000002",
    "bike-display":   "33333333-0000-0000-0000-000000000003",
    "spare-parts":    "33333333-0000-0000-0000-000000000004",
    "counter":        "33333333-0000-0000-0000-000000000005",
    "queue":          "33333333-0000-0000-0000-000000000006",
}

# archetype: (zone visit plan [(zone, min_s, max_s)], reach_counter_prob, name)
ARCHETYPES = [
    # Browser: wanders displays, rarely buys
    ([("entrance", 5, 15), ("e-bike-display", 60, 400), ("bike-display", 40, 300)], 0.15, "browser"),
    # Serious buyer: long dwell on one display, usually reaches counter
    ([("entrance", 5, 10), ("e-bike-display", 200, 600)], 0.75, "serious"),
    # Quick errand: straight to spare parts / counter
    ([("entrance", 3, 8), ("spare-parts", 30, 120)], 0.85, "errand"),
    # Walk-out: enters, looks, leaves fast
    ([("entrance", 5, 20), ("bike-display", 20, 90)], 0.02, "walkout"),
]
ARCHETYPE_WEIGHTS = [0.40, 0.20, 0.25, 0.15]

DWELL_THRESHOLDS = [60, 180, 300]


def hourly_arrival_rate(hour: int) -> float:
    """Expected visitors per hour — showroom open 9:00-19:00."""
    curve = {9: 6, 10: 10, 11: 14, 12: 18, 13: 16, 14: 20, 15: 26, 16: 28, 17: 22, 18: 12}
    return curve.get(hour, 0)


class Sim:
    def __init__(self, day: datetime, db_path: str):
        self.day = day
        self.events = []
        self.db = sqlite3.connect(db_path)
        self.db.execute("""create table if not exists vision_events (
            event_id text primary key, site_id text, camera_id text, zone_id text,
            track_id text, event_type text, ts text, metadata text)""")
        self.db.execute("delete from vision_events")
        self.db.commit()

    def emit(self, etype, track_id, ts, zone=None, metadata=None):
        self.events.append((
            str(uuid.uuid4()), SITE_ID, CAMERA_ID,
            ZONES.get(zone) if zone else None,
            track_id, etype, ts.isoformat(), json.dumps(metadata or {}),
        ))

    def simulate_visitor(self, entry: datetime, staff_busy_factor: float):
        plan, counter_prob, archetype = random.choices(ARCHETYPES, ARCHETYPE_WEIGHTS)[0]
        tid = f"sim-{entry.strftime('%H%M%S')}-{random.randint(1000,9999)}"
        t = entry
        self.emit("enter_site", tid, t)

        for zone, lo, hi in plan:
            self.emit("enter_zone", tid, t, zone)
            dwell = random.randint(lo, hi)
            for thr in DWELL_THRESHOLDS:
                if dwell >= thr:
                    self.emit("dwell_threshold", tid, t + timedelta(seconds=thr), zone,
                              {"threshold_s": thr})
            # Staff engagement: serious buyers attract staff if not too busy
            if archetype == "serious" and random.random() > staff_busy_factor:
                resp = random.randint(30, 240)
                if resp < dwell:
                    self.emit("staff_engage", tid, t + timedelta(seconds=resp), zone,
                              {"response_s": resp})
            t += timedelta(seconds=dwell)
            self.emit("exit_zone", tid, t, zone, {"dwell_s": dwell})

        if random.random() < counter_prob:
            # Join queue; abandonment probability grows with staff busyness
            self.emit("enter_zone", tid, t, "queue")
            self.emit("queue_join", tid, t, "queue")
            wait = int(random.expovariate(1 / (60 + 240 * staff_busy_factor)))
            abandon = wait > 300 and random.random() < 0.6
            t += timedelta(seconds=min(wait, 600))
            if abandon:
                self.emit("queue_leave", tid, t, "queue", {"wait_s": wait, "abandoned": True})
            else:
                self.emit("queue_served", tid, t, "queue", {"wait_s": wait})
                self.emit("enter_zone", tid, t, "counter")
                svc = random.randint(60, 300)
                t += timedelta(seconds=svc)
                self.emit("exit_zone", tid, t, "counter", {"dwell_s": svc})

        self.emit("exit_site", tid, t)

    def run(self):
        for hour in range(9, 19):
            rate = hourly_arrival_rate(hour)
            n = max(0, int(random.gauss(rate, rate * 0.2)))
            staff_busy = min(0.9, rate / 30)   # busier hours => slower staff
            for _ in range(n):
                entry = self.day.replace(hour=hour, minute=random.randint(0, 59),
                                         second=random.randint(0, 59))
                self.simulate_visitor(entry, staff_busy)

        self.db.executemany(
            "insert into vision_events values (?,?,?,?,?,?,?,?)", self.events)
        self.db.commit()
        print(f"Simulated {len({e[4] for e in self.events})} visitors, "
              f"{len(self.events)} events -> vision_events")


if __name__ == "__main__":
    day = datetime(2026, 8, 1, tzinfo=timezone.utc)   # a Saturday
    Sim(day, "simon_vision_test.db").run()

"""
Phase 2, Step 1: the edge pipeline running on RECORDED video.
YOLO11 detect -> ByteTrack -> zone engine -> events -> SQLite -> rollup.
Same code path as live RTSP; only the video source differs.
"""

import json
import sqlite3
import time
import uuid
from collections import defaultdict

import cv2
from ultralytics import YOLO

VIDEO = "test_video.mp4"
DB = "phase2_step1.db"

# Zones in normalized coords for this scene (left half = "entry-side",
# right half = "display-side", proving zone transitions fire)
ZONES = [
    {"name": "left-zone",  "poly": [(0.00, 0.0), (0.50, 0.0), (0.50, 1.0), (0.00, 1.0)]},
    {"name": "right-zone", "poly": [(0.50, 0.0), (1.00, 0.0), (1.00, 1.0), (0.50, 1.0)]},
]
DWELL_THRESHOLDS = [5, 10, 20]   # seconds, scaled down for a 50s clip


def point_in_poly(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def main():
    db = sqlite3.connect(DB)
    db.execute("drop table if exists vision_events")
    db.execute("""create table vision_events (
        event_id text, track_id text, event_type text,
        zone text, ts real, metadata text)""")

    model = YOLO("yolo11n.pt")
    cap = cv2.VideoCapture(VIDEO)
    fps = cap.get(cv2.CAP_PROP_FPS)

    state = {}  # track_id -> {zones, entered_at, fired, last_seen, first_seen}
    events = []
    frame_i = 0
    t_start = time.time()

    def emit(etype, tid, ts, zone=None, meta=None):
        events.append((str(uuid.uuid4()), f"trk-{tid}", etype, zone, ts,
                       json.dumps(meta or {})))

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        ts = frame_i / fps
        frame_i += 1
        if frame_i % 2:                      # ~6 fps effective, like production
            continue

        r = model.track(frame, persist=True, tracker="bytetrack.yaml",
                        classes=[0], conf=0.35, verbose=False)[0]

        seen = set()
        h, w = frame.shape[:2]
        if r.boxes.id is not None:
            for box, tid in zip(r.boxes.xyxy, r.boxes.id):
                tid = int(tid)
                seen.add(tid)
                x1, y1, x2, y2 = box.tolist()
                pt = (((x1 + x2) / 2) / w, y2 / h)   # feet anchor

                if tid not in state:
                    state[tid] = {"zones": set(), "entered_at": {},
                                  "fired": set(), "first_seen": ts, "last_seen": ts}
                    emit("enter_site", tid, ts)
                s = state[tid]
                s["last_seen"] = ts

                cur = {z["name"] for z in ZONES if point_in_poly(pt, z["poly"])}
                for zn in cur - s["zones"]:
                    s["entered_at"][zn] = ts
                    emit("enter_zone", tid, ts, zn)
                for zn in s["zones"] - cur:
                    emit("exit_zone", tid, ts, zn,
                         {"dwell_s": round(ts - s["entered_at"].pop(zn, ts), 1)})
                for zn in cur:
                    d = ts - s["entered_at"].get(zn, ts)
                    for thr in DWELL_THRESHOLDS:
                        if d >= thr and (zn, thr) not in s["fired"]:
                            s["fired"].add((zn, thr))
                            emit("dwell_threshold", tid, ts, zn, {"threshold_s": thr})
                s["zones"] = cur

        for tid in [t for t in state if t not in seen
                    and ts - state[t]["last_seen"] > 2.0 and "gone" not in state[t]]:
            state[tid]["gone"] = True
            emit("exit_site", tid, state[tid]["last_seen"])

    wall = time.time() - t_start
    db.executemany("insert into vision_events values (?,?,?,?,?,?)", events)
    db.commit()

    # ---- Mini rollup: sessions from real events ----
    tracks = defaultdict(lambda: {"enter": None, "exit": None, "zones": [],
                                  "dwell": defaultdict(float)})
    for _, tid, etype, zone, ts, meta in events:
        m = json.loads(meta)
        t = tracks[tid]
        if etype == "enter_site":
            t["enter"] = ts
        elif etype == "exit_site":
            t["exit"] = ts
        elif etype == "enter_zone" and (not t["zones"] or t["zones"][-1] != zone):
            t["zones"].append(zone)
        elif etype == "exit_zone":
            t["dwell"][zone] += m.get("dwell_s", 0)

    print(f"Processed {frame_i} frames ({frame_i/fps:.0f}s of video) "
          f"in {wall:.0f}s wall time on CPU")
    print(f"Events written: {len(events)}")
    print(f"Unique people tracked: {len(tracks)}\n")
    print(f"{'Track':8} {'In@':>6} {'Out@':>6} {'Dur':>5}  Zone journey")
    for tid, t in sorted(tracks.items(), key=lambda kv: kv[1]['enter'] or 0):
        dur = (t["exit"] or 50) - (t["enter"] or 0)
        journey = " > ".join(t["zones"]) or "-"
        print(f"{tid:8} {t['enter']:>5.1f}s {(t['exit'] or 49.6):>5.1f}s "
              f"{dur:>4.0f}s  {journey}")

    crossings = sum(1 for t in tracks.values() if len(t["zones"]) > 1)
    print(f"\nZone crossings (left<->right transitions): {crossings}")
    print("Event type counts:",
          dict(sorted(((e, sum(1 for x in events if x[2] == e))
                       for e in {x[2] for x in events}))))


if __name__ == "__main__":
    main()

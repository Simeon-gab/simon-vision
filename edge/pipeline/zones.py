"""
ZoneEngine: pure geometry, no ML, no heavy dependencies.
Holds zone polygons (normalized 0..1 coords), watches each track's anchor
point, and fires business events: enter/exit zone, dwell thresholds,
queue join/leave, enter/exit site.

Zone polygons come from config.yaml, later pushed down from the SIMON
dashboard — reconfiguring a site never requires a site visit.
"""


def point_in_poly(pt, poly) -> bool:
    """Ray-casting point-in-polygon. pt=(x,y), poly=[(x,y), ...] normalized."""
    x, y = pt
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


class ZoneEngine:
    def __init__(self, zone_defs: list[dict], emitter, lost_after_s: float = 3.0):
        self.emitter = emitter
        self.zones = [
            {
                "zone_id": z["zone_id"],
                "name": z["name"],
                "type": z.get("type", "display"),
                "poly": [tuple(p) for p in z["polygon"]],
            }
            for z in zone_defs
        ]
        self.state: dict[int, dict] = {}
        self.lost_after_s = lost_after_s

    def update(self, tracks: list[dict], ts: float):
        seen = set()

        for t in tracks:
            tid, pt = t["track_id"], t["point"]
            seen.add(tid)

            if tid not in self.state:
                self.state[tid] = {"zones": set(), "zone_entered_at": {},
                                   "fired": set(), "last_seen": ts}
                self.emitter.emit("enter_site", track_id=tid, ts=ts)
            s = self.state[tid]
            s["last_seen"] = ts

            current = {z["zone_id"] for z in self.zones
                       if point_in_poly(pt, z["poly"])}
            prev = s["zones"]

            # Exits BEFORE entries, so zone crossings read in journey order
            for zid in prev - current:
                entered = s["zone_entered_at"].pop(zid, ts)
                self.emitter.emit("exit_zone", track_id=tid, zone_id=zid, ts=ts,
                                  metadata={"dwell_s": round(ts - entered, 1)})
                if self._zone(zid)["type"] == "queue":
                    self.emitter.emit("queue_leave", track_id=tid, zone_id=zid, ts=ts,
                                      metadata={"wait_s": round(ts - entered, 1)})

            for zid in current - prev:
                s["zone_entered_at"][zid] = ts
                self.emitter.emit("enter_zone", track_id=tid, zone_id=zid, ts=ts)
                if self._zone(zid)["type"] == "queue":
                    self.emitter.emit("queue_join", track_id=tid, zone_id=zid, ts=ts)

            for zid in current:
                dwell = ts - s["zone_entered_at"].get(zid, ts)
                for thr in self.emitter.dwell_thresholds:
                    if dwell >= thr and (zid, thr) not in s["fired"]:
                        s["fired"].add((zid, thr))
                        self.emitter.emit("dwell_threshold", track_id=tid,
                                          zone_id=zid, ts=ts,
                                          metadata={"threshold_s": thr})

            s["zones"] = current

        # Fix for the documented Step-1 edge case: when a track disappears,
        # close any zones it was still inside BEFORE emitting exit_site,
        # so every enter_zone gets a matching exit_zone.
        for tid in list(self.state.keys()):
            if tid not in seen and ts - self.state[tid]["last_seen"] > self.lost_after_s:
                s = self.state[tid]
                for zid in s["zones"]:
                    entered = s["zone_entered_at"].pop(zid, s["last_seen"])
                    self.emitter.emit("exit_zone", track_id=tid, zone_id=zid,
                                      ts=s["last_seen"],
                                      metadata={"dwell_s": round(s["last_seen"] - entered, 1),
                                                "closed_on_track_loss": True})
                self.emitter.emit("exit_site", track_id=tid, ts=s["last_seen"])
                del self.state[tid]

    def replace_zones(self, zone_defs: list[dict], ts: float) -> int:
        """Hot-swap zone geometry from a config push. Every open zone is
        closed first (exit_zone with its dwell, so rollup totals stay exact),
        track state is KEPT so nobody gets a duplicate enter_site, and the
        next update() re-enters zones under the new geometry. Returns the
        number of zone visits closed."""
        closed = 0
        for tid, s in self.state.items():
            for zid in list(s["zones"]):
                entered = s["zone_entered_at"].pop(zid, ts)
                self.emitter.emit("exit_zone", track_id=tid, zone_id=zid, ts=ts,
                                  metadata={"dwell_s": round(ts - entered, 1),
                                            "closed_on_zone_update": True})
                if self._zone(zid)["type"] == "queue":
                    self.emitter.emit("queue_leave", track_id=tid, zone_id=zid,
                                      ts=ts, metadata={"wait_s": round(ts - entered, 1)})
                closed += 1
            s["zones"] = set()
            s["fired"] = set()
        self.zones = [
            {"zone_id": z["zone_id"], "name": z["name"],
             "type": z.get("type", "display"),
             "poly": [tuple(p) for p in z["polygon"]]}
            for z in zone_defs
        ]
        return closed

    def _zone(self, zone_id):
        return next(z for z in self.zones if z["zone_id"] == zone_id)

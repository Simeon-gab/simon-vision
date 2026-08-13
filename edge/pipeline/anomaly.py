"""
AnomalyMonitor: after-hours & restricted-zone alerts, near-free on the
existing event stream (PHASES.md, Phase 2).

Sits between ZoneEngine and EventEmitter: passes every event through, and
adds an 'anomaly' event (schema metadata.kind: after_hours | restricted_zone)
when a person enters the site outside business hours or enters a zone typed
'restricted'. Pure stdlib — business hours come from config, timezone via
zoneinfo, never hardcoded.

business_hours config (local times, 24h; null/missing day = closed):
  site:
    timezone: "Africa/Lagos"
    business_hours:
      mon: ["09:00", "19:00"]
      ...
      sun: null
"""

from datetime import datetime
from zoneinfo import ZoneInfo

DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def is_open(dt_local: datetime, business_hours: dict) -> bool:
    """True if the site is open at this local time. Handles overnight
    spans (close < open, e.g. 20:00-02:00). Unknown/missing day = closed."""
    span = business_hours.get(DAY_KEYS[dt_local.weekday()])
    if not span:
        return False
    open_t, close_t = span
    now = dt_local.strftime("%H:%M")
    if close_t < open_t:                      # overnight
        return now >= open_t or now < close_t
    return open_t <= now < close_t


class AnomalyMonitor:
    def __init__(self, emitter, timezone: str, business_hours: dict | None,
                 restricted_zone_ids=frozenset()):
        self.emitter = emitter
        self.tz = ZoneInfo(timezone)
        self.business_hours = business_hours or {}
        self.restricted = frozenset(restricted_zone_ids)

    @property
    def dwell_thresholds(self):
        return self.emitter.dwell_thresholds

    def emit(self, event_type: str, track_id, ts: float, zone_id=None,
             metadata=None):
        self.emitter.emit(event_type, track_id=track_id, ts=ts,
                          zone_id=zone_id, metadata=metadata)

        if event_type == "enter_site" and self.business_hours and \
                not is_open(datetime.fromtimestamp(ts, tz=self.tz),
                            self.business_hours):
            self.emitter.emit("anomaly", track_id=track_id, ts=ts,
                              metadata={"kind": "after_hours"})
        elif event_type == "enter_zone" and zone_id in self.restricted:
            self.emitter.emit("anomaly", track_id=track_id, ts=ts,
                              zone_id=zone_id,
                              metadata={"kind": "restricted_zone"})

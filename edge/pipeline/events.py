"""
EventEmitter: shapes events into the vision_events schema and hands them
to the LocalBuffer. Also emits edge heartbeats (fps, buffer depth, status).
"""

import json
import time
import uuid
from datetime import datetime, timezone


class EventEmitter:
    def __init__(self, site_id: str, camera_id: str, buffer, dwell_thresholds):
        self.site_id = site_id
        self.camera_id = camera_id
        self.buffer = buffer
        self.dwell_thresholds = dwell_thresholds
        self._last_heartbeat = 0.0

    def emit(self, event_type: str, track_id, ts: float, zone_id=None, metadata=None):
        self.buffer.put({
            "event_id": str(uuid.uuid4()),
            "site_id": self.site_id,
            "camera_id": self.camera_id,
            "zone_id": zone_id,
            "track_id": f"{self.camera_id[:8]}-{track_id}-{datetime.now().strftime('%Y%m%d')}",
            "event_type": event_type,
            "ts": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
            "metadata": json.dumps(metadata or {}),
        })

    def heartbeat(self, status: str = "ok", fps: float | None = None):
        self.buffer.put_heartbeat({
            "site_id": self.site_id,
            "camera_id": self.camera_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "fps": fps,
            "buffer_depth": self.buffer.depth(),
            "status": status,
        })

    def tick(self):
        now = time.time()
        if now - self._last_heartbeat >= 60:
            self._last_heartbeat = now
            self.heartbeat()

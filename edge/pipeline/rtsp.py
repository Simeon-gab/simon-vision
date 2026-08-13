"""
RTSPSource: resilient live-stream reader for Phase 2 Step 2.

A background thread pulls frames from the camera as fast as it delivers them
and keeps only the LATEST frame; the pipeline consumes at its own pace
(target_fps) without RTSP buffer lag building up behind a slow model.

Failure behavior:
- read failures release the capture and reconnect with exponential backoff
  (1s, 2s, 4s ... capped), forever — NEPA/ISP blips need no operator.
- stats() exposes connection state, receive fps, reconnect count and the age
  of the newest frame so main.py can report honest heartbeat statuses.

cv2 is imported lazily so the pure helpers below stay testable without
OpenCV installed.
"""

import threading
import time


def backoff_delay(attempt: int, base_s: float = 1.0, cap_s: float = 60.0) -> float:
    """Exponential backoff for reconnect attempt N (0-based), capped."""
    return min(cap_s, base_s * (2 ** attempt))


def health_status(connected: bool, last_frame_age_s: float | None,
                  processed_fps: float | None, target_fps: float,
                  buffer_depth: int, stall_after_s: float = 10.0,
                  sync_lag_depth: int = 5000) -> str:
    """Map stream/pipeline stats onto the edge_heartbeats status enum."""
    if not connected or last_frame_age_s is None or last_frame_age_s > stall_after_s:
        return "camera_down"
    if buffer_depth >= sync_lag_depth:
        return "sync_lag"
    if processed_fps is not None and processed_fps < 0.5 * target_fps:
        return "degraded"
    return "ok"


class LatestFrame:
    """Single-slot frame holder. take() hands out each frame at most once,
    so the consumer never re-processes a stale frame during a stall."""

    def __init__(self):
        self._lock = threading.Lock()
        self._frame = None
        self._ts = None
        self._seq = 0
        self._taken_seq = 0

    def put(self, frame, ts: float):
        with self._lock:
            self._frame = frame
            self._ts = ts
            self._seq += 1

    def take(self):
        with self._lock:
            if self._seq == self._taken_seq:
                return None, None
            self._taken_seq = self._seq
            return self._frame, self._ts

    @property
    def last_ts(self):
        with self._lock:
            return self._ts


class RTSPSource:
    def __init__(self, url: str, reconnect_base_s: float = 1.0,
                 reconnect_cap_s: float = 60.0):
        self.url = url
        self.reconnect_base_s = reconnect_base_s
        self.reconnect_cap_s = reconnect_cap_s
        self._latest = LatestFrame()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._connected = False
        self._frames_received = 0
        self._reconnects = 0
        self._window_start = time.time()
        self._window_frames = 0

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="rtsp-reader")
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def read(self):
        """Latest unseen (frame, ts) or (None, None). Never blocks."""
        return self._latest.take()

    def stats(self) -> dict:
        now = time.time()
        with self._lock:
            window_s = max(now - self._window_start, 1e-6)
            receive_fps = self._window_frames / window_s
            self._window_start = now
            self._window_frames = 0
            last_ts = self._latest.last_ts
            return {
                "connected": self._connected,
                "frames_received": self._frames_received,
                "reconnects": self._reconnects,
                "receive_fps": round(receive_fps, 2),
                "last_frame_age_s": (now - last_ts) if last_ts else None,
            }

    # ---- reader thread ----

    def _run(self):
        import cv2
        cap = None
        attempt = 0
        while not self._stop.is_set():
            if cap is None:
                cap = cv2.VideoCapture(self.url)
                if not cap.isOpened():
                    cap.release()
                    cap = None
                    with self._lock:
                        self._connected = False
                    self._stop.wait(backoff_delay(attempt, self.reconnect_base_s,
                                                  self.reconnect_cap_s))
                    attempt += 1
                    continue
                with self._lock:
                    self._connected = True
                    if attempt > 0:
                        self._reconnects += 1
                attempt = 0

            ok, frame = cap.read()
            if not ok:
                cap.release()
                cap = None
                with self._lock:
                    self._connected = False
                continue

            self._latest.put(frame, time.time())
            with self._lock:
                self._frames_received += 1
                self._window_frames += 1

        if cap is not None:
            cap.release()

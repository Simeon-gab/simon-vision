"""
SIMON Vision — Edge Box Pipeline (Phase 2 Step 2)
One process per camera: RTSP -> YOLO person detect -> ByteTrack -> zone engine
-> event emitter -> SQLite buffer (sync thread ships to Supabase when online).

Design rules:
- 5-10 FPS is enough for counting/zones; don't burn compute on 30 FPS.
- No video is stored. Events only. NDPA posture: numbers, not faces.
- Everything must survive power/internet loss: buffer locally, sync later.

Usage:
  python main.py                      # live RTSP from config.yaml
  python main.py --video clip.mp4     # recorded footage through the SAME
                                      # production path (SIMS footage runs)
"""

import argparse
import os
import signal
import threading
import time

import yaml

from zones import ZoneEngine
from events import EventEmitter
from buffer import LocalBuffer, sync_loop
from rtsp import RTSPSource, health_status
from anomaly import AnomalyMonitor

HEARTBEAT_EVERY_S = 60


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def build(cfg, buffer_path: str | None = None):
    from ultralytics import YOLO
    cam = cfg["camera"]
    model = YOLO(cfg["model"]["weights"])
    buffer = LocalBuffer(buffer_path or cfg["buffer"]["sqlite_path"])
    emitter = EventEmitter(
        site_id=cfg["site_id"],
        camera_id=cam["camera_id"],
        buffer=buffer,
        dwell_thresholds=cfg["events"]["dwell_thresholds_s"],
    )
    site = cfg.get("site", {})
    sink = AnomalyMonitor(
        emitter,
        timezone=site.get("timezone", "UTC"),
        business_hours=site.get("business_hours"),
        restricted_zone_ids={z["zone_id"] for z in cam["zones"]
                             if z.get("type") == "restricted"},
    )
    zones = ZoneEngine(cam["zones"], sink)
    return model, buffer, emitter, zones


def detect_tracks(model, frame, conf: float) -> list[dict]:
    r = model.track(frame, persist=True, tracker="bytetrack.yaml",
                    classes=[0], conf=conf, verbose=False)[0]
    tracks = []
    if r.boxes.id is not None:
        h, w = frame.shape[:2]
        for box, tid in zip(r.boxes.xyxy, r.boxes.id):
            x1, y1, x2, y2 = box.tolist()
            # Anchor = bottom-center of bbox (feet), normalized so zone
            # polygons are resolution-independent.
            tracks.append({"track_id": int(tid),
                           "point": (((x1 + x2) / 2) / w, y2 / h)})
    return tracks


def maybe_start_sync(cfg, buffer_path: str):
    sb = cfg.get("supabase", {})
    url = sb.get("url", "")
    key = os.environ.get(sb.get("service_key_env", ""), "")
    if not key or "YOUR-PROJECT" in url:
        print("[main] sync disabled (no Supabase key/url configured); "
              "events buffer locally only")
        return
    threading.Thread(target=sync_loop, args=(buffer_path, url, key),
                     daemon=True, name="sync").start()
    print("[main] sync thread started")


def run_live(cfg, stop: threading.Event):
    cam = cfg["camera"]
    target_fps = cfg["model"]["target_fps"]
    conf = cfg["model"]["conf"]
    buffer_path = cfg["buffer"]["sqlite_path"]

    model, buffer, emitter, zones = build(cfg)
    maybe_start_sync(cfg, buffer_path)

    src = RTSPSource(cam["rtsp_url"]).start()
    target_dt = 1.0 / target_fps
    last_hb = 0.0
    window_start = time.time()
    window_processed = 0

    print(f"[main] live pipeline up: {cam['camera_id']} @ target {target_fps} fps")
    try:
        while not stop.is_set():
            t0 = time.time()
            frame, ts = src.read()
            if frame is not None:
                zones.update(detect_tracks(model, frame, conf), ts=ts)
                window_processed += 1
            else:
                # No new frame: still advance track-loss timers so people who
                # left during a camera stall get their exit events.
                zones.update([], ts=time.time())

            now = time.time()
            if now - last_hb >= HEARTBEAT_EVERY_S:
                last_hb = now
                s = src.stats()
                processed_fps = window_processed / max(now - window_start, 1e-6)
                window_start, window_processed = now, 0
                status = health_status(
                    connected=s["connected"],
                    last_frame_age_s=s["last_frame_age_s"],
                    processed_fps=processed_fps,
                    target_fps=target_fps,
                    buffer_depth=buffer.depth(),
                )
                emitter.heartbeat(status=status, fps=round(processed_fps, 2))
                print(f"[hb] status={status} fps={processed_fps:.1f} "
                      f"recv_fps={s['receive_fps']} reconnects={s['reconnects']} "
                      f"buffer={buffer.depth()}")

            elapsed = time.time() - t0
            if elapsed < target_dt:
                stop.wait(target_dt - elapsed)
    finally:
        src.stop()
        # Close out anyone still on-site so sessions are complete.
        zones.update([], ts=time.time() + zones.lost_after_s + 1)
        emitter.heartbeat(status="camera_down", fps=0)
        print("[main] shut down cleanly; open tracks closed")


def run_video(cfg, video_path: str, buffer_path: str, stop: threading.Event):
    """Recorded footage through the production path. Timestamps come from the
    video clock, so dwell math is correct regardless of processing speed."""
    import cv2
    conf = cfg["model"]["conf"]
    target_fps = cfg["model"]["target_fps"]

    model, buffer, emitter, zones = build(cfg, buffer_path=buffer_path)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise SystemExit(f"cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(fps / target_fps))
    # Anchor timestamps so the clip ENDS at wall-clock now: recorded footage
    # validates the same recent-time queries the dashboard uses.
    total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    t_base = time.time() - (total_frames / fps if total_frames else 0)

    t_wall = time.time()
    frame_i = 0
    processed = 0
    last_ts = t_base
    while not stop.is_set():
        ok, frame = cap.read()
        if not ok:
            break
        ts = t_base + frame_i / fps
        frame_i += 1
        if (frame_i - 1) % step:
            continue
        zones.update(detect_tracks(model, frame, conf), ts=ts)
        processed += 1
        last_ts = ts
    cap.release()

    # Flush: close every open track past the loss timeout.
    zones.update([], ts=last_ts + zones.lost_after_s + 1)
    wall = time.time() - t_wall
    print(f"[video] {video_path}: {frame_i} frames ({frame_i / fps:.0f}s) "
          f"processed {processed} @ {fps / step:.1f} eff-fps in {wall:.0f}s wall")
    print(f"[video] events buffered: {buffer.depth()} -> {buffer_path}")


def main():
    ap = argparse.ArgumentParser(description="SIMON Vision edge pipeline")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--video", help="run a recorded file instead of live RTSP")
    ap.add_argument("--buffer", help="override buffer sqlite path")
    args = ap.parse_args()

    cfg = load_config(args.config)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    if args.video:
        run_video(cfg, args.video,
                  args.buffer or "video_test_outbox.db", stop)
    else:
        if args.buffer:
            cfg["buffer"]["sqlite_path"] = args.buffer
        run_live(cfg, stop)


if __name__ == "__main__":
    main()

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
from config_sync import resolve_zones, zones_changed, cache_path_for
import log

HEARTBEAT_EVERY_S = 60
ZONE_REFRESH_EVERY_S = 300   # pull zone config from Supabase this often


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def load_dotenv_if_present(path: str) -> None:
    """Dev convenience: read KEY=value lines from a .env file into os.environ
    WITHOUT overriding variables the environment already sets (systemd
    EnvironmentFile / the shell win). Never logs values."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


def select_camera(cfg: dict, camera_id: str | None = None) -> dict:
    """Normalise single-camera (`camera:`) and multi-camera (`cameras:`)
    configs into one with `cfg["camera"]` set. With several cameras each
    process gets its own outbox: <sqlite_path stem>-<id8><ext>."""
    cams = cfg.get("cameras")
    if cams:
        if camera_id:
            matches = [c for c in cams if c["camera_id"] == camera_id]
            if not matches:
                raise SystemExit(f"--camera {camera_id} not in config "
                                 f"({', '.join(c['camera_id'] for c in cams)})")
            cam = matches[0]
        elif len(cams) == 1:
            cam = cams[0]
        else:
            raise SystemExit("config lists several cameras: pass --camera <id> "
                             "or run edge/run_site.py")
        cfg = dict(cfg)
        cfg["camera"] = cam
        if len(cams) > 1:
            root, ext = os.path.splitext(cfg["buffer"]["sqlite_path"])
            cfg["buffer"] = {**cfg["buffer"],
                             "sqlite_path": f"{root}-{cam['camera_id'][:8]}{ext or '.db'}"}
    elif "camera" not in cfg:
        raise SystemExit("config needs a `camera:` block or a `cameras:` list")
    return cfg


def build(cfg, buffer_path: str | None = None, local_zones: bool = False):
    from ultralytics import YOLO
    cam = cfg["camera"]
    model = YOLO(cfg["model"]["weights"])
    buffer_path = buffer_path or cfg["buffer"]["sqlite_path"]
    buffer = LocalBuffer(buffer_path)
    # Zones are config pushed from the dashboard: Supabase -> cache -> yaml.
    zone_defs, source = resolve_zones(cfg, cache_path_for(buffer_path),
                                      force_config=local_zones)
    log.info("zones", f"{len(zone_defs)} zones from {source}", source=source,
             zones=", ".join(f"{z['name']}({z['type']})" for z in zone_defs))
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
        restricted_zone_ids=_restricted_ids(zone_defs),
    )
    zones = ZoneEngine(zone_defs, sink)
    return model, buffer, emitter, zones, sink, zone_defs


def _restricted_ids(zone_defs):
    return {z["zone_id"] for z in zone_defs if z.get("type") == "restricted"}


def refresh_zones(cfg, buffer_path, zones, sink, current_defs, ts):
    """Periodic config pull. Only a *successful remote fetch* that differs
    from what is running triggers a hot swap; cache/config sources never
    override a running configuration."""
    new_defs, source = resolve_zones(cfg, cache_path_for(buffer_path))
    if source != "supabase" or not zones_changed(current_defs, new_defs):
        return current_defs
    closed = zones.replace_zones(new_defs, ts=ts)
    sink.restricted = frozenset(_restricted_ids(new_defs))
    log.info("zones", "config updated from dashboard", zones=len(new_defs),
             reentered=closed)
    return new_defs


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
        log.warn("main", "sync disabled (no Supabase key/url configured); "
                 "events buffer locally only")
        return
    threading.Thread(target=sync_loop, args=(buffer_path, url, key),
                     daemon=True, name="sync").start()
    log.info("main", "sync thread started")


def run_live(cfg, stop: threading.Event, local_zones: bool = False):
    cam = cfg["camera"]
    target_fps = cfg["model"]["target_fps"]
    conf = cfg["model"]["conf"]
    buffer_path = cfg["buffer"]["sqlite_path"]

    model, buffer, emitter, zones, sink, zone_defs = build(cfg, local_zones=local_zones)
    maybe_start_sync(cfg, buffer_path)

    src = RTSPSource(cam["rtsp_url"]).start()
    target_dt = 1.0 / target_fps
    last_hb = 0.0
    last_zone_check = time.time()
    window_start = time.time()
    window_processed = 0

    log.info("main", "live pipeline up", target_fps=target_fps)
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
            if not local_zones and now - last_zone_check >= ZONE_REFRESH_EVERY_S:
                last_zone_check = now
                zone_defs = refresh_zones(cfg, buffer_path, zones, sink, zone_defs, ts=now)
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
                (log.info if status == "ok" else log.warn)(
                    "hb", status, fps=round(processed_fps, 1),
                    recv_fps=s["receive_fps"], reconnects=s["reconnects"],
                    buffer=buffer.depth())

            elapsed = time.time() - t0
            if elapsed < target_dt:
                stop.wait(target_dt - elapsed)
    finally:
        src.stop()
        # Close out anyone still on-site so sessions are complete.
        zones.update([], ts=time.time() + zones.lost_after_s + 1)
        emitter.heartbeat(status="camera_down", fps=0)
        log.info("main", "shut down cleanly; open tracks closed")


def run_video(cfg, video_path: str, buffer_path: str, stop: threading.Event,
              local_zones: bool = False):
    """Recorded footage through the production path. Timestamps come from the
    video clock, so dwell math is correct regardless of processing speed."""
    import cv2
    conf = cfg["model"]["conf"]
    target_fps = cfg["model"]["target_fps"]

    model, buffer, emitter, zones, _sink, _defs = build(cfg, buffer_path=buffer_path,
                                                     local_zones=local_zones)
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
    log.info("video", f"{video_path}: {frame_i} frames ({frame_i / fps:.0f}s) "
             f"processed {processed} @ {fps / step:.1f} eff-fps in {wall:.0f}s wall")
    log.info("video", f"events buffered: {buffer.depth()} -> {buffer_path}")


def main():
    ap = argparse.ArgumentParser(description="SIMON Vision edge pipeline")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--video", help="run a recorded file instead of live RTSP")
    ap.add_argument("--buffer", help="override buffer sqlite path")
    ap.add_argument("--camera", help="camera_id to run when the config lists several")
    ap.add_argument("--local-zones", action="store_true",
                    help="use the zones block in the config file; skip Supabase/cache")
    args = ap.parse_args()

    cfg = select_camera(load_config(args.config), args.camera)
    log.bind(camera=cfg["camera"]["camera_id"][:8])
    # .env in the repo root (two levels above edge/pipeline) or next to the config.
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "..", "..", ".env"),
                      os.path.join(os.path.dirname(os.path.abspath(args.config)), ".env")):
        load_dotenv_if_present(candidate)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    if args.video:
        run_video(cfg, args.video,
                  args.buffer or "video_test_outbox.db", stop,
                  local_zones=args.local_zones)
    else:
        if args.buffer:
            cfg["buffer"]["sqlite_path"] = args.buffer
        run_live(cfg, stop, local_zones=args.local_zones)


if __name__ == "__main__":
    main()

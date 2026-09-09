"""
Preflight for an edge box, meant to be run on the site visit before the
service goes live:

    python edge/doctor.py --config edge/config.yaml

Checks, in order, and prints PASS/WARN/FAIL for each:
  python version, required imports, YOLO weights on disk, config parses and
  has cameras/zones, each RTSP stream opens and yields a frame, Supabase is
  reachable with the key from the environment, and zones exist in Supabase
  for every camera. Exit code 1 if anything FAILs.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline"))

RESULTS: list[tuple[str, str, str]] = []


def report(level: str, name: str, detail: str = ""):
    RESULTS.append((level, name, detail))
    print(f"[{level:4}] {name}" + (f": {detail}" if detail else ""), flush=True)


def check_python():
    v = sys.version_info
    (report("PASS", "python", f"{v[0]}.{v[1]}") if v >= (3, 10)
     else report("FAIL", "python", f"{v[0]}.{v[1]} < 3.10"))


def check_imports():
    for mod in ("cv2", "ultralytics", "yaml", "supabase", "lap"):
        try:
            __import__(mod)
            report("PASS", f"import {mod}")
        except Exception as e:
            report("FAIL", f"import {mod}", str(e))


def check_config(path: str) -> dict | None:
    """Pure config validation; returns the parsed config or None."""
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except Exception as e:
        report("FAIL", "config parse", f"{path}: {e}")
        return None
    problems = validate_config(cfg)
    for p in problems:
        report("FAIL" if not p.startswith("warn:") else "WARN", "config", p.removeprefix("warn:"))
    if not problems:
        report("PASS", "config", path)
    return cfg


def validate_config(cfg: dict) -> list[str]:
    """Returns human-readable problems; 'warn:' prefix for non-fatal ones."""
    out: list[str] = []
    if not cfg.get("site_id"):
        out.append("site_id missing")
    cams = cfg.get("cameras") or ([cfg["camera"]] if cfg.get("camera") else [])
    if not cams:
        out.append("no cameras (need `cameras:` list or `camera:` block)")
    for c in cams:
        cid = c.get("camera_id", "?")
        if not c.get("rtsp_url") or "user:pass@" in c.get("rtsp_url", ""):
            out.append(f"camera {cid[:8]}: rtsp_url is a placeholder")
        if "REPLACE" in " ".join(z.get("zone_id", "") for z in c.get("zones", [])):
            out.append(f"warn:camera {cid[:8]}: placeholder zone ids in yaml "
                       f"(fine if zones are pushed from the dashboard)")
    sb = cfg.get("supabase") or {}
    if not sb.get("url") or "YOUR-PROJECT" in sb.get("url", ""):
        out.append("warn:supabase.url not set (events will buffer locally only)")
    if not os.environ.get(sb.get("service_key_env", "SUPABASE_SERVICE_KEY"), ""):
        out.append("warn:service key env var not set (events will buffer locally only)")
    bp = (cfg.get("buffer") or {}).get("sqlite_path")
    if not bp:
        out.append("buffer.sqlite_path missing")
    return out


def check_weights(cfg: dict):
    w = (cfg.get("model") or {}).get("weights", "yolo11n.pt")
    if os.path.exists(w):
        report("PASS", "weights", w)
    else:
        report("FAIL", "weights", f"{w} not found in {os.getcwd()} "
                                  f"(ultralytics would try to download it)")


def check_rtsp(cfg: dict, timeout_s: float = 10.0):
    try:
        import cv2
    except Exception:
        return
    cams = cfg.get("cameras") or [cfg["camera"]]
    for c in cams:
        url = c.get("rtsp_url", "")
        tag = c.get("camera_id", "?")[:8]
        if not url or "user:pass@" in url:
            report("FAIL", f"rtsp {tag}", "placeholder url")
            continue
        t0 = time.time()
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        ok = False
        while time.time() - t0 < timeout_s:
            ok, frame = cap.read()
            if ok:
                h, w = frame.shape[:2]
                report("PASS", f"rtsp {tag}", f"{w}x{h} first frame in {time.time() - t0:.1f}s")
                break
        cap.release()
        if not ok:
            report("FAIL", f"rtsp {tag}", f"no frame within {timeout_s:.0f}s")


def check_supabase(cfg: dict):
    sb = cfg.get("supabase") or {}
    url = sb.get("url", "")
    key = os.environ.get(sb.get("service_key_env", "SUPABASE_SERVICE_KEY"), "")
    if not url or "YOUR-PROJECT" in url or not key:
        report("WARN", "supabase", "not configured; skipping")
        return
    try:
        from supabase import create_client
        client = create_client(url, key)
        site = client.table("sites").select("site_id,name").eq("site_id", cfg["site_id"]).execute().data
        if not site:
            report("FAIL", "supabase", f"site {cfg['site_id']} not in sites table")
            return
        report("PASS", "supabase", f"site '{site[0]['name']}' reachable")
        cams = cfg.get("cameras") or [cfg["camera"]]
        for c in cams:
            zones = (client.table("zones").select("name,zone_type")
                     .eq("camera_id", c["camera_id"]).eq("active", True).execute().data)
            if zones:
                report("PASS", f"zones {c['camera_id'][:8]}",
                       ", ".join(f"{z['name']}({z['zone_type']})" for z in zones))
            else:
                report("WARN", f"zones {c['camera_id'][:8]}",
                       "none in Supabase; yaml zones will be used")
    except Exception as e:
        report("FAIL", "supabase", f"{type(e).__name__}: {e}")


def main():
    ap = argparse.ArgumentParser(description="SIMON Vision edge preflight")
    ap.add_argument("--config", default="edge/config.yaml")
    ap.add_argument("--skip-rtsp", action="store_true")
    args = ap.parse_args()

    from main import load_dotenv_if_present
    load_dotenv_if_present(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

    check_python()
    check_imports()
    cfg = check_config(args.config)
    if cfg:
        check_weights(cfg)
        if not args.skip_rtsp:
            check_rtsp(cfg)
        check_supabase(cfg)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    warns = [r for r in RESULTS if r[0] == "WARN"]
    print(f"\n{len(RESULTS) - len(fails) - len(warns)} pass, {len(warns)} warn, {len(fails)} fail")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

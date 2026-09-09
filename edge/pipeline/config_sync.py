"""
Zone config sync: "zones are config, not code" (rule 5).

Zones are drawn in the dashboard and stored in Supabase `zones`. The edge
box pulls them at startup and periodically, so reconfiguring a site never
requires a site visit. Resolution order, offline-first:

  1. Supabase (if url + service key are configured and reachable)
  2. local cache written on the last successful fetch (survives outages
     and reboots while the ISP is down)
  3. the zones block in config.yaml (first boot, or no zones pushed yet)

Only structured zone rows move; nothing here touches video or events.
"""

import json
import os
import time

import log


def remote_creds(cfg) -> tuple[str, str] | None:
    sb = cfg.get("supabase") or {}
    url = sb.get("url") or ""
    key = os.environ.get(sb.get("service_key_env", "SUPABASE_SERVICE_KEY"), "")
    if not url or "YOUR-PROJECT" in url or not key:
        return None
    return url, key


def fetch_zones_supabase(url: str, key: str, camera_id: str) -> list[dict]:
    from supabase import create_client
    rows = (create_client(url, key).table("zones")
            .select("zone_id,name,zone_type,polygon")
            .eq("camera_id", camera_id)
            .eq("active", True)
            .order("created_at")
            .execute().data)
    return [normalize_zone({"zone_id": r["zone_id"], "name": r["name"],
                            "type": r["zone_type"], "polygon": r["polygon"]})
            for r in rows]


def normalize_zone(z: dict) -> dict:
    return {
        "zone_id": str(z["zone_id"]),
        "name": z["name"],
        "type": z.get("type", "display"),
        "polygon": [[float(x), float(y)] for x, y in z["polygon"]],
    }


def zones_changed(a: list[dict], b: list[dict]) -> bool:
    key = lambda zs: json.dumps([normalize_zone(z) for z in zs], sort_keys=True)
    return key(a) != key(b)


def cache_path_for(buffer_path: str) -> str:
    return buffer_path + ".zones.json"


def save_cache(path: str, camera_id: str, zones: list[dict]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"camera_id": camera_id, "fetched_at": time.time(),
                   "zones": zones}, f)
    os.replace(tmp, path)


def load_cache(path: str, camera_id: str) -> list[dict] | None:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if d.get("camera_id") != camera_id or not d.get("zones"):
        return None
    return [normalize_zone(z) for z in d["zones"]]


def resolve_zones(cfg, cache_path: str, fetcher=None,
                  force_config: bool = False) -> tuple[list[dict], str]:
    """Return (zones, source) with source in {'supabase', 'cache', 'config'}."""
    cam = cfg["camera"]
    camera_id = cam["camera_id"]
    config_zones = [normalize_zone(z) for z in cam.get("zones", [])]
    if force_config:
        return config_zones, "config"

    creds = remote_creds(cfg)
    if creds:
        try:
            zones = (fetcher or fetch_zones_supabase)(*creds, camera_id)
            if zones:
                save_cache(cache_path, camera_id, zones)
                return zones, "supabase"
            # Camera exists but nobody has pushed zones yet: fall through.
        except Exception as e:  # network down, auth, schema - all non-fatal
            log.warn("zones", "remote fetch failed; falling back",
                     error=f"{type(e).__name__}: {e}")

    cached = load_cache(cache_path, camera_id)
    if cached:
        return cached, "cache"
    return config_zones, "config"

"""
Print the SIMON read contract (simon_site_summary) for the site in .env,
exactly as the assistant would receive it, plus a rendered example answer
that follows the grounding contract (docs/SIMON_TOOL.md).

    python scripts/simon_summary.py [--days 7] [--json]
"""

import argparse
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sync_once import load_env_file, ROOT


def render(s: dict) -> str:
    """Deterministic, grounded rendering: caveats first, then numbers,
    observation only. This is what a SIMON answer must contain."""
    site, w, t = s["site"], s["window"], s["totals"]
    lines = [f"{site['name']}, last {w['days']} day(s) ({w['timezone']}):"]
    for c in s["caveats"]:
        lines.append(f"  caveat: {c}")
    lines.append(f"  visitors {t['visitors']}, staff sessions {t['staff_sessions']}, "
                 f"peak occupancy {t['peak_occupancy']}")
    if t["avg_dwell_s"] is not None:
        lines.append(f"  avg dwell {t['avg_dwell_s']}s, counter reach {t['counter_reach_rate']:.0%}, "
                     f"walkouts {t['walkout_rate']:.0%}")
    if s["busiest_hour"]:
        b = s["busiest_hour"]
        lines.append(f"  busiest hour {b['hour_local']} with {b['visitors']} arrivals")
    if s["zone_attention"]:
        top = s["zone_attention"][0]
        lines.append(f"  most attention: {top['zone']} ({top['total_dwell_s']}s total dwell)")
    if s["open_alerts"]:
        lines.append("  open alerts: " + ", ".join(
            f"{a['kind']}{' (' + a['camera'] + ')' if a['camera'] else ''}" for a in s["open_alerts"]))
    f = s["freshness"]
    lines.append(f"  freshness: last heartbeat {f['last_heartbeat'] or 'never'}, "
                 f"last rollup hour {f['last_rollup_hour'] or 'none'}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--json", action="store_true", help="raw response only")
    args = ap.parse_args()

    load_env_file(ROOT / ".env")
    site_id = os.environ.get("SITE_ID") or os.environ.get("SIMON_SITE_ID")
    from supabase import create_client
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    s = client.rpc("simon_site_summary", {"p_site_id": site_id, "p_days": args.days}).execute().data
    if args.json:
        print(json.dumps(s, indent=2))
    else:
        print(render(s))


if __name__ == "__main__":
    main()

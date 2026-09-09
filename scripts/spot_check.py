"""
Phase 2 exit measurement: "counts match manual spot checks".

Someone counts people entering during one hour (tally sheet), then:

    python scripts/spot_check.py --hour 2026-09-15T11 --manual 42 --by "Ada"

The script reads that hour's traffic_in from site_metrics_hourly, appends
a row to docs/validation/spot_checks.csv (hour, manual, system, error %,
who) and prints the running accuracy across all checks. Exit criterion
used in docs/PHASES.md: median absolute error <= 10% over >= 10 checks
spread across days and hours.

    python scripts/spot_check.py --report      # just the running summary
"""

import argparse
import csv
import os
import pathlib
import statistics
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sync_once import load_env_file, ROOT

CSV = ROOT / "docs" / "validation" / "spot_checks.csv"
FIELDS = ["hour_local", "manual", "system", "error_pct", "checked_by", "recorded_at"]


def error_pct(manual: int, system: int) -> float | None:
    if manual == 0:
        return None if system == 0 else 100.0
    return round(abs(system - manual) / manual * 100, 1)


def load_rows() -> list[dict]:
    if not CSV.exists():
        return []
    with open(CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summary(rows: list[dict]) -> str:
    errs = [float(r["error_pct"]) for r in rows if r["error_pct"] not in ("", "None")]
    if not errs:
        return "no checks yet"
    med = statistics.median(errs)
    ok = "MET" if len(errs) >= 10 and med <= 10 else "not met"
    return (f"{len(errs)} checks, median abs error {med:.1f}%, "
            f"worst {max(errs):.1f}% -> Phase 2 exit {ok} "
            f"(needs >= 10 checks and median <= 10%)")


def system_count(hour_local: str, site_id: str) -> int | None:
    """traffic_in for the site-local hour, via the rollup table only."""
    load_env_file(ROOT / ".env")
    from supabase import create_client
    from zoneinfo import ZoneInfo
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    tz = client.table("sites").select("timezone").eq("site_id", site_id).single().execute().data["timezone"]
    local = datetime.fromisoformat(hour_local).replace(tzinfo=ZoneInfo(tz))
    hour_utc = local.astimezone(timezone.utc).isoformat()
    rows = (client.table("site_metrics_hourly").select("traffic_in")
            .eq("site_id", site_id).eq("hour", hour_utc).execute().data)
    return rows[0]["traffic_in"] if rows else None


def main():
    ap = argparse.ArgumentParser(description="record a manual spot check against the rollups")
    ap.add_argument("--hour", help="site-local hour, e.g. 2026-09-15T11")
    ap.add_argument("--manual", type=int, help="people counted entering during that hour")
    ap.add_argument("--by", default="", help="who counted")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    rows = load_rows()
    if args.report or not args.hour:
        print(summary(rows))
        return

    load_env_file(ROOT / ".env")
    site_id = os.environ.get("SITE_ID") or os.environ.get("SIMON_SITE_ID")
    if not site_id:
        raise SystemExit("SITE_ID missing from .env")
    sys_count = system_count(args.hour, site_id)
    if sys_count is None:
        raise SystemExit(f"no rollup row for {args.hour} yet; run the rollup first")

    err = error_pct(args.manual, sys_count)
    row = {"hour_local": args.hour, "manual": args.manual, "system": sys_count,
           "error_pct": "" if err is None else err, "checked_by": args.by,
           "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    CSV.parent.mkdir(parents=True, exist_ok=True)
    new = not CSV.exists()
    with open(CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    rows.append(row)
    print(f"{args.hour}: manual {args.manual}, system {sys_count}, error {err}%")
    print(summary(rows))


if __name__ == "__main__":
    main()

#!/usr/bin/env bash
# Install / upgrade the SIMON Vision edge pipeline on a Linux box.
#
#   sudo bash edge/deploy/install.sh                    # pipeline + rollup timer
#   sudo bash edge/deploy/install.sh --with-dashboard   # ... plus the LAN dashboard
#
# Idempotent: re-running upgrades code + deps and restarts the service.
# Layout:
#   /opt/simon-vision            code (rsync of this repo, minus dev bits)
#   /opt/simon-vision/venv       python venv with edge/requirements.txt
#   /etc/simon-vision/config.yaml, /etc/simon-vision/env   site config + secrets
#   /var/lib/simon-vision        outbox sqlite + zone cache (offline buffer)
set -euo pipefail

WITH_DASHBOARD=0
for arg in "$@"; do
  case "$arg" in
    --with-dashboard) WITH_DASHBOARD=1 ;;
    *) echo "unknown option: $arg"; exit 1 ;;
  esac
done

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP=/opt/simon-vision
CFG=/etc/simon-vision
STATE=/var/lib/simon-vision
SVC=simon-vision

if [[ $EUID -ne 0 ]]; then echo "run as root (sudo)"; exit 1; fi
command -v python3 >/dev/null || { echo "python3 missing"; exit 1; }
PYV=$(python3 -c 'import sys;print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
echo "python3 $PYV"

id -u simon >/dev/null 2>&1 || useradd --system --home "$STATE" --shell /usr/sbin/nologin simon

mkdir -p "$APP" "$CFG" "$STATE"
rsync -a --delete \
  --exclude .git --exclude node_modules --exclude '.next' --exclude '__pycache__' \
  --exclude 'dashboard/.env.local' \
  --exclude '*.db' --exclude 'data/samples/*.mp4' --exclude 'data/samples/*.MP4' \
  "$REPO/" "$APP/"

if [[ ! -x "$APP/venv/bin/python" ]]; then
  python3 -m venv "$APP/venv"
fi
"$APP/venv/bin/pip" install --upgrade pip >/dev/null
"$APP/venv/bin/pip" install -r "$APP/edge/requirements.txt"

# YOLO weights: keep a copy under /opt so the box never needs internet for them.
if [[ -f "$REPO/yolo11n.pt" ]]; then cp -n "$REPO/yolo11n.pt" "$APP/yolo11n.pt"; fi

# First install: seed config + env from templates; never overwrite live ones.
[[ -f "$CFG/config.yaml" ]] || cp "$APP/edge/config.yaml" "$CFG/config.yaml"
[[ -f "$CFG/env" ]] || { cp "$APP/edge/deploy/env.example" "$CFG/env"; chmod 600 "$CFG/env"; }

# Point the buffer at the state dir unless the site config already does.
if ! grep -q "$STATE" "$CFG/config.yaml"; then
  sed -i "s#sqlite_path:.*#sqlite_path: \"$STATE/outbox.db\"#" "$CFG/config.yaml"
fi

chown -R simon:simon "$STATE" "$APP"
chown root:root "$CFG/env"

if [[ $WITH_DASHBOARD -eq 1 ]]; then
  command -v npm >/dev/null || { echo "npm missing (install Node 20+ for --with-dashboard)"; exit 1; }
  [[ -f "$CFG/dashboard.env" ]] || { cp "$APP/edge/deploy/dashboard.env.example" "$CFG/dashboard.env"; chmod 600 "$CFG/dashboard.env"; }
  ( cd "$APP/dashboard" && npm ci --no-audit --no-fund && npm run build )
  chown -R simon:simon "$APP/dashboard"
  install -m 644 "$APP/edge/deploy/$SVC-dashboard.service" "/etc/systemd/system/$SVC-dashboard.service"
fi

install -m 644 "$APP/edge/deploy/$SVC.service" "/etc/systemd/system/$SVC.service"
install -m 644 "$APP/edge/deploy/$SVC-rollup.service" "/etc/systemd/system/$SVC-rollup.service"
install -m 644 "$APP/edge/deploy/$SVC-rollup.timer" "/etc/systemd/system/$SVC-rollup.timer"
systemctl daemon-reload
systemctl enable "$SVC" >/dev/null
systemctl enable --now "$SVC-rollup.timer" >/dev/null
if [[ $WITH_DASHBOARD -eq 1 ]]; then systemctl enable "$SVC-dashboard" >/dev/null; fi

echo
echo "Installed. Next:"
echo "  1. edit $CFG/config.yaml   (site_id, cameras, rtsp_url, supabase.url)"
echo "  2. put SUPABASE_URL, SUPABASE_SERVICE_KEY (and SITE_ID) in $CFG/env"
echo "  3. $APP/venv/bin/python $APP/edge/doctor.py --config $CFG/config.yaml   # preflight"
echo "  4. systemctl restart $SVC && journalctl -u $SVC -f"
echo "  rollup runs every 15 min via $SVC-rollup.timer: systemctl list-timers | grep simon"
if [[ $WITH_DASHBOARD -eq 1 ]]; then
  echo "  dashboard: fill $CFG/dashboard.env (incl. DASHBOARD_PASSWORD), then"
  echo "             systemctl restart $SVC-dashboard  ->  http://<box-ip>:3000"
fi

# Edge box deployment

Target: any Linux mini-PC on the site LAN (x86 NUC-class or Jetson). CPU is
enough for a few cameras at 640x360 and 8 fps with `yolo11n`.

## Install

```bash
git clone https://github.com/Simeon-gab/simon-vision.git && cd simon-vision
sudo bash edge/deploy/install.sh
```

The script creates the `simon` system user, installs code to `/opt/simon-vision`
with a venv, seeds `/etc/simon-vision/config.yaml` and `/etc/simon-vision/env`
from the templates (never overwriting live ones), points the outbox at
`/var/lib/simon-vision/outbox.db`, and enables the `simon-vision` systemd unit.

## Configure

1. `/etc/simon-vision/config.yaml`: `site_id`, one `cameras:` entry per
   camera with its RTSP URL, `supabase.url`. Zones can stay as placeholders
   if they are drawn in the dashboard; the box pulls them.
2. `/etc/simon-vision/env`: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, and
   `SITE_ID` for this site (chmod 600). The key lives on this box only.
3. Preflight, on site, before enabling:

   ```bash
   /opt/simon-vision/venv/bin/python /opt/simon-vision/edge/doctor.py --config /etc/simon-vision/config.yaml
   ```

   It checks Python, imports, weights, config, every RTSP stream (first
   frame within 10 s), Supabase reachability and that zones exist per camera.
   Exit code 1 on any FAIL.

## Run

```bash
sudo systemctl restart simon-vision
journalctl -u simon-vision -f          # one [hb] line per camera per minute
```

`run_site.py` supervises one `main.py` process per camera and restarts any
that die (2 s .. 60 s backoff). `systemctl stop` sends SIGTERM, which is
forwarded so every open track gets its exit events before the process ends.

## Rollup on the box

`simon-vision-rollup.timer` runs `scripts/rollup_supabase.py` every 15 minutes
(2 minutes after boot, catching up if the box was off). Events become
`visitor_sessions` and `site_metrics_hourly` without any cloud job or laptop.

```bash
systemctl list-timers | grep simon          # next/last run
journalctl -u simon-vision-rollup -n 20     # last output
systemctl start simon-vision-rollup         # run now
```

## Upgrade

Pull the repo and re-run `install.sh`; it rsyncs code, updates deps and
restarts the service. Config, env and the outbox are untouched.

## What leaves the box

Only rows for `vision_events` and `edge_heartbeats`, over HTTPS to Supabase
with the service key. No frames, no clips, no embeddings.

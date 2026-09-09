"""
Site supervisor: one pipeline process per camera, restarted on failure.

    python edge/run_site.py --config edge/config.yaml

Each child is `python edge/pipeline/main.py --config <cfg> --camera <id>`,
so every camera gets its own outbox and sync thread (a crash in one never
stalls another). Exits are restarted with exponential backoff (2 s .. 60 s);
a clean SIGINT/SIGTERM here is forwarded to every child and waited for so
open tracks get their exit events.
"""

import argparse
import os
import signal
import subprocess
import sys
import time

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "pipeline"))
import log  # noqa: E402
MAIN = os.path.join(HERE, "pipeline", "main.py")
BACKOFF_MIN_S, BACKOFF_MAX_S = 2.0, 60.0
HEALTHY_AFTER_S = 120.0   # a child alive this long resets its backoff


def camera_ids(cfg: dict) -> list[str]:
    if cfg.get("cameras"):
        return [c["camera_id"] for c in cfg["cameras"]]
    if cfg.get("camera"):
        return [cfg["camera"]["camera_id"]]
    raise SystemExit("config has no cameras")


class Child:
    def __init__(self, config_path: str, camera_id: str, extra_args: list[str]):
        self.config_path = config_path
        self.camera_id = camera_id
        self.extra_args = extra_args
        self.proc: subprocess.Popen | None = None
        self.backoff = BACKOFF_MIN_S
        self.started_at = 0.0
        self.next_start = 0.0

    @property
    def tag(self) -> str:
        return self.camera_id[:8]

    def start(self):
        cmd = [sys.executable, MAIN, "--config", self.config_path,
               "--camera", self.camera_id, *self.extra_args]
        self.proc = subprocess.Popen(cmd)
        self.started_at = time.time()
        log.info("site", "child started", camera=self.tag, pid=self.proc.pid)

    def poll(self, now: float):
        """Restart if dead and due; reset backoff after a healthy run."""
        if self.proc is None:
            if now >= self.next_start:
                self.start()
            return
        rc = self.proc.poll()
        if rc is None:
            if now - self.started_at > HEALTHY_AFTER_S:
                self.backoff = BACKOFF_MIN_S
            return
        ran = now - self.started_at
        log.warn("site", "child exited", camera=self.tag, rc=rc,
                 ran_s=round(ran), restart_in_s=round(self.backoff))
        self.proc = None
        self.next_start = now + self.backoff
        self.backoff = min(self.backoff * 2, BACKOFF_MAX_S)

    def stop(self, grace_s: float = 15.0):
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            self.proc.send_signal(signal.SIGTERM if os.name != "nt" else signal.CTRL_BREAK_EVENT)
        except (OSError, ValueError):
            self.proc.terminate()
        try:
            self.proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main():
    ap = argparse.ArgumentParser(description="SIMON Vision site supervisor")
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--local-zones", action="store_true")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    extra = ["--local-zones"] if args.local_zones else []
    children = [Child(args.config, cid, extra) for cid in camera_ids(cfg)]

    stopping = False

    def on_signal(*_):
        nonlocal stopping
        stopping = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, on_signal)

    log.info("site", f"supervising {len(children)} camera(s)",
             cameras=", ".join(c.tag for c in children))
    try:
        while not stopping:
            now = time.time()
            for c in children:
                c.poll(now)
            time.sleep(1.0)
    finally:
        log.info("site", "stopping children")
        for c in children:
            c.stop()
        log.info("site", "done")


if __name__ == "__main__":
    main()
